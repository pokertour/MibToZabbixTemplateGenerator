import json
import re
from dataclasses import replace

import pytest
import yaml

from mibstudio.mib import MibObject
from mibstudio.template import Item, TemplateConfig, build_template, export_yaml, load_project, save_project


def selected(mib, *names):
    return [Item(o, selected=True) for o in mib.objects if o.name in names]


def test_scalars_columns_enums_and_traps(mib):
    items = selected(mib, "reading", "sensorState", "sensorEnergy", "sensorAlert", "sensorOld")
    exported = build_template(items, TemplateConfig())["zabbix_export"]
    assert "template_groups" in exported
    template = exported["templates"][0]
    scalar = template["items"][0]
    assert scalar["snmp_oid"].endswith(".2.0")
    assert scalar["value_type"] == "FLOAT"
    assert scalar["preprocessing"] == [{"type": "MULTIPLIER", "parameters": ["0.1"]}]
    assert scalar["units"] == "°C"
    discovery = template["discovery_rules"][0]
    assert discovery["snmp_oid"] == "discovery[{#SNMPVALUE},1.3.6.1.4.1.99999.1.1.2]"
    assert len(discovery["item_prototypes"]) == 2
    assert discovery["item_prototypes"][0]["snmp_oid"].endswith(".2.{#SNMPINDEX}")
    assert discovery["item_prototypes"][1]["value_type"] == "UNSIGNED"
    assert template["valuemaps"][0]["mappings"][2] == {"value": "-1", "newvalue": "failed"}
    trap = template["items"][1]
    assert trap["type"] == "SNMP_TRAP"
    assert trap["delay"] == "0" and trap["trends"] == "0"
    assert "snmp_oid" not in trap
    expression = trap["key"][len('snmptrap["') : -2]
    assert re.search(expression, "SNMPv2-MIB::snmpTrapOID.0 = OID: .1.3.6.1.4.1.99999.0.1\n")
    assert not re.search(expression, "OID: .1.3.6.1.4.1.99999.0.10\n")


def test_fixed_index_and_keys(mib):
    item = selected(mib, "sensorState")[0]
    item.discovery = False
    with pytest.raises(ValueError, match="index"):
        build_template([item], TemplateConfig())
    item.index = "1.4"
    data = build_template([item], TemplateConfig())["zabbix_export"]["templates"][0]["items"][0]
    assert data["snmp_oid"].endswith(".1.1.2.1.4")
    assert data["key"] == "snmp.sensorstate[1.4]"
    other = replace(item, index="2")
    assert len(build_template([item, other], TemplateConfig())["zabbix_export"]["templates"][0]["items"]) == 2
    with pytest.raises(ValueError, match="dupliquée"):
        build_template([item, item], TemplateConfig())


def test_zabbix_60_and_deterministic_export(mib):
    items = selected(mib, "reading")
    config = TemplateConfig(version="6.0")
    content = export_yaml(items, config)
    assert content == export_yaml(items, config)
    assert "groups" in yaml.safe_load(content)["zabbix_export"]
    assert "template_groups" not in yaml.safe_load(content)["zabbix_export"]


def test_validation(mib):
    with pytest.raises(ValueError, match="Sélectionner"):
        build_template([], TemplateConfig())
    items = selected(mib, "reading")
    with pytest.raises(ValueError, match="Intervalle"):
        build_template(items, TemplateConfig(delay="-1m"))
    items[0].oid = ""
    with pytest.raises(ValueError, match="OID"):
        build_template(items, TemplateConfig())
    blocked = selected(mib, "sensorIndex")
    with pytest.raises(ValueError, match="accès"):
        build_template(blocked, TemplateConfig())


def test_no_numeric_trends_for_text():
    item = Item(MibObject("label", "1.3.6.1.4.1.9999.1", "DisplayString"), selected=True)
    data = build_template([item], TemplateConfig())["zabbix_export"]["templates"][0]["items"][0]
    assert data["trends"] == "0" and data["value_type"] == "TEXT"


def test_project_roundtrip_is_portable_and_has_no_connection_details(mib, tmp_path):
    path = tmp_path / "project.json"
    items = selected(mib, "sensorState", "reading")
    items[0].tags = "component:sensor, site:Paris"
    items[1].delay = "5m"
    config = TemplateConfig(name="Équipement test")
    sources = {"missing-original-path/device.mib": "original source text"}
    save_project(str(path), items, config, sources, {"test": "1.3.6.1.4.1.9"})
    loaded, new_config, new_sources, overrides = load_project(str(path))
    assert loaded == items and new_config == config and new_sources == sources
    assert overrides["test"] == "1.3.6.1.4.1.9"
    assert not ({"community", "auth_password", "priv_password", "host"} & json.loads(path.read_text()).keys())
    assert export_yaml(loaded, new_config) == export_yaml(items, config)


def test_empty_edits_survive_project_load(mib, tmp_path):
    item = selected(mib, "reading")[0]
    item.units = item.scale = item.description = ""
    path = tmp_path / "empty.json"
    save_project(str(path), [item], TemplateConfig(), {}, {})
    loaded = load_project(str(path))[0][0]
    assert loaded.units == loaded.scale == loaded.description == ""


def test_uuid_version_and_literal_descriptions(mib):
    import uuid

    item = selected(mib, "reading")[0]
    item.description = ("Possible values: '2D', '3D'. " * 20).strip()
    content = export_yaml([item], TemplateConfig())
    template = yaml.safe_load(content)["zabbix_export"]["templates"][0]
    assert uuid.UUID(template["uuid"]).version == 4
    assert template["items"][0]["description"] == item.description
    assert "description: |-" in content


@pytest.mark.parametrize(
    "content", ["[]", "{}", '{"format":"mib-studio","version":1,"config":{},"items":null}']
)
def test_invalid_project_is_rejected(tmp_path, content):
    path = tmp_path / "bad.json"
    path.write_text(content, encoding="utf-8")
    with pytest.raises(ValueError):
        load_project(str(path))
