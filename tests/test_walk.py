import csv
import io
from dataclasses import replace

import pytest
import yaml

from mibstudio.snmp import SnmpValue
from mibstudio.template import TemplateConfig, export_yaml, load_project, save_project
from mibstudio.walk import items_from_walk, parse_walk, read_walk, walk_value_type


def test_numeric_walk_preserves_exact_instance_oids():
    result = read_walk("tests/fixtures/device.walk")
    assert len(result.values) == 11 and not result.warnings
    items = items_from_walk(result.values, "device.walk")
    assert not any(item.selected for item in items)
    assert all(item.obj.kind == "instance" for item in items)
    for item in items:
        item.selected = True
    config = TemplateConfig()
    document = yaml.safe_load(export_yaml(items, config))["zabbix_export"]["templates"][0]
    assert "discovery_rules" not in document
    records = document["items"]
    assert [record["snmp_oid"] for record in records] == [value.oid for value in result.values]
    assert records[0]["snmp_oid"] == "1.3.6.1.2.1.1.1.0"  # no .0.0
    assert records[3]["snmp_oid"] == "1.3.6.1.2.1.2.2.1.2.1"  # no .1.0
    assert records[9]["snmp_oid"] == "1.3.6.1.4.1.99999.11.10.0.0.1"  # full IP index
    assert records[0]["value_type"] == "TEXT"
    assert records[1]["value_type"] == "UNSIGNED"
    assert records[7]["value_type"] == "UNSIGNED"
    assert records[8]["value_type"] == records[10]["value_type"] == "FLOAT"
    assert all("units" not in record and "preprocessing" not in record for record in records)


def test_symbolic_noise_missing_values_and_duplicates_are_reported():
    result = parse_walk("""# test dump
SNMPv2-MIB::sysName.0 = STRING: "Cannot resolve this without MIB"
.1.3.6.1.2.1.1.5.0 = STRING: "router"
.1.3.6.1.2.1.1.5.0 = STRING: "duplicate"
.1.3.6.1.2.1.1.6.0 = No Such Object available on this agent at this OID
.1.3.6.1.2.1.1.7.0 = NULL
Timeout: No response from host
""")
    assert len(result.values) == 1
    assert len(result.warnings) == 5
    assert any("-On" in warning for warning in result.warnings)
    assert result.values[0].value == '"router"'


def test_wrapped_strings_hex_and_unknown_types():
    result = parse_walk(""".1.3.6.1.4.1.999.1.0 = STRING: "Line one
    line two = still text"
.1.3.6.1.4.1.999.2.0 = Hex-STRING: AB CD
    EF 01
.1.3.6.1.4.1.999.3.0 = "INTEGER: 100"
.1.3.6.1.4.1.999.4.0 = 123
""")
    assert len(result.values) == 4
    assert "line two = still text" in result.values[0].value
    assert "EF 01" in result.values[1].value
    items = items_from_walk(result.values, "pasted")
    assert all(item.value_type == "TEXT" for item in items)


def test_escaped_quotes_do_not_swallow_next_oid():
    result = parse_walk(r""".1.3.6.1.4.1.999.1.0 = STRING: "hello \" world"
.1.3.6.1.4.1.999.2.0 = INTEGER: 1""")
    assert len(result.values) == 2


def test_csv_roundtrip_and_failed_results():
    stream = io.StringIO(newline="")
    writer = csv.writer(stream)
    writer.writerow(["oid", "type", "value", "elapsed_ms", "ok"])
    writer.writerow(["1.3.6.1.4.1.999.1.0", "OctetString", 'hello, world\n"quoted"', 2.5, True])
    writer.writerow(["1.3.6.1.4.1.999.2.0", "Integer", "-5", 1, True])
    writer.writerow(["1.3.6.1.4.1.999.3.0", "NoSuchInstance", "absent", 2, False])
    result = parse_walk(stream.getvalue(), csv_format=True)
    assert len(result.values) == 2 and len(result.warnings) == 1
    assert result.values[0].value == 'hello, world\n"quoted"'
    assert result.values[0].elapsed_ms == 2.5
    assert items_from_walk(result.values, "test.csv")[1].value_type == "FLOAT"
    with pytest.raises(ValueError, match="CSV"):
        parse_walk("name,number\nfoo,1", csv_format=True)


def test_walk_project_is_portable_without_sample_values(tmp_path):
    values = [SnmpValue("1.3.6.1.4.1.999.1.0", "Counter64", "SAMPLED_SECRET", 1)]
    items = items_from_walk(values, "device.walk")
    items[0] = replace(items[0], selected=True, name="Energy", units="Wh")
    path = tmp_path / "project.json"
    save_project(str(path), items, TemplateConfig(), {}, {})
    assert "SAMPLED_SECRET" not in path.read_text(encoding="utf-8")
    loaded, config, sources, overrides = load_project(str(path))
    assert sources == overrides == {}
    assert loaded == items
    assert loaded[0].polling_oid() == "1.3.6.1.4.1.999.1.0"
    assert export_yaml(loaded, config) == export_yaml(items, config)


@pytest.mark.parametrize(
    "syntax,expected",
    [
        ("INTEGER", "FLOAT"),
        ("Integer", "FLOAT"),
        ("Counter64", "UNSIGNED"),
        ("TimeTicks", "UNSIGNED"),
        ("Opaque: Float", "FLOAT"),
        ("IpAddress", "TEXT"),
        ("STRING", "TEXT"),
        ("Unknown", "TEXT"),
    ],
)
def test_walk_value_types(syntax, expected):
    assert walk_value_type(syntax) == expected


def test_read_legacy_encoding(tmp_path):
    path = tmp_path / "legacy.walk"
    path.write_bytes('.1.3.6.1.2.1.1.5.0 = STRING: "équipement"'.encode("cp1252"))
    assert "équipement" in read_walk(str(path)).values[0].value


def test_live_walk_results_use_exact_oids():
    values = [
        SnmpValue("1.3.6.1.4.1.99.1.1", "Integer", "1", 1),
        SnmpValue("1.3.6.1.4.1.99.1.1", "Integer", "2", 1),
        SnmpValue("1.3.6.1.4.1.99.2.1", "NoSuchInstance", "", 1, False),
    ]
    items = items_from_walk(values, "live")
    assert len(items) == 1 and items[0].polling_oid() == values[0].oid
