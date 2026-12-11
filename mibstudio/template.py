"""Validated, deterministic Zabbix YAML export and portable project files."""

from __future__ import annotations

import json
import re
import uuid
from dataclasses import asdict, dataclass
from pathlib import Path

import yaml

from .mib import MibObject, normalize_oid

SUPPORTED_VERSIONS = ("6.0", "6.4", "7.0", "7.2", "7.4", "8.0")
VALUE_TYPES = ("UNSIGNED", "FLOAT", "CHAR", "TEXT", "LOG")
NAMESPACE = uuid.UUID("c14571eb-4723-482f-b808-4ddab95a0480")


def uid(*parts: str) -> str:
    # Stable identifiers with the version and variant bits required by Zabbix.
    return uuid.UUID(bytes=uuid.uuid5(NAMESPACE, "|".join(parts)).bytes, version=4).hex


def value_type(syntax: str) -> str:
    if re.search(r"Counter(?:32|64)?|Gauge(?:32)?|Unsigned32|TimeTicks", syntax):
        return "UNSIGNED"
    if re.search(r"Integer32|INTEGER", syntax):
        # Zabbix UNSIGNED cannot represent negative INTEGER values.
        return "FLOAT"
    return "TEXT"


def validate_interval(value: str, label: str = "Intervalle") -> str:
    if not re.fullmatch(r"[1-9]\d*[smhdw]?", value):
        raise ValueError(f"{label} invalide : {value}. Exemples : 30s, 1m, 1h, 7d.")
    return value


@dataclass
class Item:
    obj: MibObject
    selected: bool = False
    name: str = ""
    key: str = ""
    oid: str = ""
    index: str = ""
    discovery: bool = True
    delay: str = ""
    history: str = "7d"
    trends: str = "90d"
    value_type: str = ""
    units: str = ""
    description: str = ""
    tags: str = "component:mib-import"
    scale: str = ""
    rate: bool = False

    def __post_init__(self):
        self.name = self.name or self.obj.name
        self.key = self.key or f"snmp.{self.obj.name.lower()}"
        self.oid = self.oid or self.obj.oid
        self.value_type = self.value_type or value_type(self.obj.syntax)
        self.description = self.description or self.obj.description
        self.units = self.units or self.obj.units
        self.scale = self.scale or self.obj.scale

    def polling_oid(self) -> str:
        oid = normalize_oid(self.oid)
        if self.obj.kind == "instance":
            return oid
        if self.obj.kind == "scalar":
            return oid + ".0"
        if self.obj.kind == "column":
            if self.discovery:
                raise ValueError(f"{self.name} : utiliser WALK pour une colonne en découverte.")
            if not re.fullmatch(r"\d+(?:\.\d+)*", self.index):
                raise ValueError(f"{self.name} : renseigner un index numérique (ex. 1 ou 10.0.0.1).")
            if any(int(x) > 4294967295 for x in self.index.split(".")):
                raise ValueError(f"{self.name} : index hors limites.")
            return oid + "." + self.index
        raise ValueError("Un trap est reçu par Zabbix, il ne se lit pas avec GET.")


@dataclass
class TemplateConfig:
    name: str = "Mon équipement SNMP"
    group: str = "Templates/Network devices"
    version: str = "7.0"
    delay: str = "1m"
    description: str = ""


def parse_tags(raw: str) -> list[dict[str, str]]:
    tags = []
    for tag in raw.split(","):
        if not tag.strip():
            continue
        name, sep, value = tag.partition(":")
        if not sep or not name.strip():
            raise ValueError("Tags : utiliser composant:valeur, séparés par des virgules.")
        tags.append({"tag": name.strip(), "value": value.strip()})
    return tags


def build_template(items: list[Item], config: TemplateConfig) -> dict:
    if not config.name.strip() or not config.group.strip():
        raise ValueError("Le nom du modèle et le groupe sont obligatoires.")
    if config.version not in SUPPORTED_VERSIONS:
        raise ValueError("Version Zabbix non prise en charge.")
    validate_interval(config.delay)
    selected = [item for item in items if item.selected]
    if not selected:
        raise ValueError("Sélectionner au moins un objet à exporter.")
    template = {
        "uuid": uid("template", config.name),
        "template": config.name.strip(),
        "name": config.name.strip(),
        "description": config.description
        or "Généré avec MIB Studio. Configurer une interface SNMP sur l’hôte dans Zabbix.",
        "groups": [{"name": config.group.strip()}],
    }
    direct, rules, maps, keys = [], {}, [], set()
    for item in selected:
        obj = item.obj
        oid = normalize_oid(item.oid)
        if obj.access in ("not-accessible", "accessible-for-notify", "write-only") and obj.kind != "trap":
            raise ValueError(f"{obj.name} : accès {obj.access}, cet objet ne peut pas être interrogé.")
        if not item.name.strip() or not re.fullmatch(r"[A-Za-z0-9_.-]+", item.key):
            raise ValueError(f"{obj.name} : nom vide ou clé invalide (lettres, chiffres, _, . et -).")
        if item.value_type not in VALUE_TYPES:
            raise ValueError(f"{obj.name} : type de valeur invalide.")
        key = item.key
        is_discovery = obj.kind == "column" and item.discovery
        if obj.kind == "column":
            key += "[{#SNMPINDEX}]" if is_discovery else f"[{item.index}]"
        if obj.kind == "trap":
            # Match the numeric notification OID, not a MIB name unknown to snmptrapd.
            expression = r"(?:^|[^0-9.])\.?" + re.escape(oid) + r"(?:[^0-9.]|$)"
            key = f'snmptrap["{expression}"]'
        if key in keys:
            raise ValueError(f"Clé dupliquée : {key}")
        keys.add(key)
        numeric = item.value_type in ("FLOAT", "UNSIGNED") and obj.kind != "trap"
        record = {
            "uuid": uid(config.name, key),
            "name": item.name + (" [{#SNMPINDEX}]" if is_discovery else ""),
            "type": "SNMP_TRAP" if obj.kind == "trap" else "SNMP_AGENT",
            "key": key,
            "delay": "0" if obj.kind == "trap" else validate_interval(item.delay or config.delay),
            "history": validate_interval(item.history, "Historique"),
            "trends": validate_interval(item.trends, "Tendances") if numeric else "0",
            "value_type": item.value_type if obj.kind != "trap" else "LOG",
            "description": item.description,
            "tags": parse_tags(item.tags),
        }
        if obj.kind != "trap":
            record["snmp_oid"] = oid + ".{#SNMPINDEX}" if is_discovery else item.polling_oid()
        if item.units and numeric:
            record["units"] = item.units
        preprocessing = []
        if item.rate:
            if not numeric:
                raise ValueError(f"{obj.name} : le calcul par seconde nécessite un type numérique.")
            preprocessing.append({"type": "CHANGE_PER_SECOND"})
        if item.scale:
            if not numeric or not re.fullmatch(r"-?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?", item.scale):
                raise ValueError(f"{obj.name} : multiplicateur numérique invalide.")
            preprocessing.append({"type": "MULTIPLIER", "parameters": [item.scale]})
        if preprocessing:
            record["preprocessing"] = preprocessing
        if obj.enums and obj.kind != "trap":
            map_name = obj.name
            if not any(m["name"] == map_name for m in maps):
                maps.append(
                    {
                        "uuid": uid(config.name, "map", map_name),
                        "name": map_name,
                        "mappings": [{"value": str(v), "newvalue": label} for v, label in obj.enums.items()],
                    }
                )
            record["valuemap"] = {"name": map_name}
        if is_discovery:
            group = obj.parent or oid.rsplit(".", 1)[0]
            if group not in rules:
                rules[group] = {
                    "uuid": uid(config.name, "discovery", group),
                    "name": f"{group} : découverte SNMP",
                    "type": "SNMP_AGENT",
                    "snmp_oid": f"discovery[{{#SNMPVALUE}},{oid}]",
                    "key": f"discovery.{group}",
                    "delay": "1h",
                    "item_prototypes": [],
                }
            rules[group]["item_prototypes"].append(record)
        else:
            direct.append(record)
    if direct:
        template["items"] = direct
    if rules:
        template["discovery_rules"] = list(rules.values())
    if maps:
        template["valuemaps"] = maps
    # Template groups were separated from host groups in Zabbix 6.2.
    group_key = "groups" if config.version == "6.0" else "template_groups"
    return {
        "zabbix_export": {
            "version": config.version,
            group_key: [{"uuid": uid("group", config.group), "name": config.group.strip()}],
            "templates": [template],
        }
    }


def export_yaml(items: list[Item], config: TemplateConfig) -> str:
    # Zabbix's Symfony parser rejects some folded, single-quoted MIB descriptions.
    # Literal blocks also keep long descriptions readable and unambiguous.
    class ExportDumper(yaml.SafeDumper):
        pass

    def represent_string(dumper, value):
        style = "|" if "\n" in value or len(value) > 100 else None
        return dumper.represent_scalar("tag:yaml.org,2002:str", value, style=style)

    ExportDumper.add_representer(str, represent_string)
    return yaml.dump(
        build_template(items, config), Dumper=ExportDumper, sort_keys=False, allow_unicode=True, width=100000
    )


def save_project(
    path: str, items: list[Item], config: TemplateConfig, sources: dict[str, str], overrides: dict[str, str]
):
    # Deliberately excludes all SNMP connection details and observed host values.
    data = {
        "format": "mib-studio",
        "version": 1,
        "config": asdict(config),
        "sources": sources,
        "overrides": overrides,
        "items": [asdict(item) for item in items],
    }
    atomic_write(path, json.dumps(data, ensure_ascii=False, indent=2))


def load_project(path: str):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict) or data.get("format") != "mib-studio" or data.get("version") != 1:
        raise ValueError("Format de projet inconnu.")
    if not isinstance(data.get("config"), dict) or not isinstance(data.get("items"), list):
        raise ValueError("Configuration ou liste d’objets invalide.")
    config = TemplateConfig(**data["config"])
    if (
        not all(isinstance(value, str) for value in asdict(config).values())
        or config.version not in SUPPORTED_VERSIONS
    ):
        raise ValueError("Configuration du modèle invalide.")
    items = []
    for raw in data["items"]:
        if not isinstance(raw, dict) or not isinstance(raw.get("obj"), dict):
            raise ValueError("Objet de projet invalide.")
        values = dict(raw)
        obj = MibObject(**values.pop("obj"))
        if obj.kind not in ("scalar", "column", "trap", "instance") or not isinstance(obj.enums, dict):
            raise ValueError("Nature ou énumération d’objet invalide.")
        if not all(isinstance(value, str) for key, value in asdict(obj).items() if key != "enums"):
            raise ValueError("Propriétés MIB invalides.")
        if not all(
            isinstance(value, bool) if key in ("selected", "discovery", "rate") else isinstance(value, str)
            for key, value in values.items()
        ):
            raise ValueError("Propriétés d’item invalides.")
        item = Item(obj, **values)
        # Empty overrides are intentional (e.g. removing inferred units or scale).
        for key, value in values.items():
            setattr(item, key, value)
        items.append(item)
    if not isinstance(data["sources"], dict) or not all(
        isinstance(k, str) and isinstance(v, str) for k, v in data["sources"].items()
    ):
        raise ValueError("Sources du projet invalides.")
    if not isinstance(data.get("overrides", {}), dict) or not all(
        isinstance(k, str) and isinstance(v, str) for k, v in data.get("overrides", {}).items()
    ):
        raise ValueError("Symboles du projet invalides.")
    overrides = {name: normalize_oid(value) for name, value in data.get("overrides", {}).items()}
    return items, config, data["sources"], overrides


def atomic_write(path: str, content: str):
    import os
    import tempfile

    target = Path(path)
    fd, temporary = tempfile.mkstemp(prefix="." + target.name, dir=target.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as stream:
            stream.write(content)
        os.replace(temporary, target)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
