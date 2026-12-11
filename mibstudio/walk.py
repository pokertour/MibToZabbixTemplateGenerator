"""Import numeric Net-SNMP walks and MIB Studio CSV without inventing instance boundaries."""

from __future__ import annotations

import csv
import io
import re
from dataclasses import dataclass, field
from pathlib import Path

from .mib import KNOWN_OIDS, MibObject, normalize_oid
from .snmp import SnmpValue
from .template import Item

# Longest labels first; a colon inside an untyped string is not a type marker.
TYPED = re.compile(
    r"^(Opaque\s*:\s*(?:Float|Double)|OBJECT IDENTIFIER|OCTET STRING|Hex-STRING|"
    r"Counter64|Counter32|Counter|Gauge32|Gauge|Unsigned32|UInteger32|INTEGER|Integer32|Integer|"
    r"Timeticks|TimeTicks|STRING|OctetString|DisplayString|IpAddress|Network Address|OID|BITS|"
    r"Float|Double|Opaque)\s*:\s*(.*)$",
    re.IGNORECASE | re.DOTALL,
)
ABSENT = re.compile(r"^(?:No Such (?:Instance|Object|Name)|No more variables|EndOfMibView|NULL\b)", re.I)
ASSIGNMENT = re.compile(r"^\s*(\S+)\s*=\s*(.*)$")


@dataclass
class WalkResult:
    values: list[SnmpValue] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def walk_oid(raw: str) -> str:
    """Numeric OIDs or standard numeric roots (iso.3..., enterprises.123...)."""
    value = raw.strip()
    if "::" in value:
        value = value.split("::", 1)[1]
        # A numeric OID after an arbitrary module prefix is still unambiguous.
    if re.fullmatch(r"\.?\d+(?:\.\d+)+", value):
        return normalize_oid(value)
    root, dot, suffix = value.partition(".")
    if dot and root in KNOWN_OIDS and re.fullmatch(r"\d+(?:\.\d+)*", suffix):
        return normalize_oid(KNOWN_OIDS[root] + "." + suffix)
    raise ValueError("OID symbolique non résolu ; réexporter le walk avec snmpwalk -On.")


def canonical_type(syntax: str) -> str:
    compact = re.sub(r"[\s-]", "", syntax).lower()
    if compact in ("integer", "integer32"):
        return "INTEGER"
    if compact in ("unsigned32", "uinteger32", "gauge", "gauge32"):
        return "Unsigned32"
    if compact in ("counter", "counter32"):
        return "Counter32"
    if compact == "counter64":
        return "Counter64"
    if compact == "timeticks":
        return "TimeTicks"
    if compact in ("float", "double", "opaque:float", "opaque:double"):
        return "Float"
    return syntax or "Unknown"


def walk_value_type(syntax: str) -> str:
    syntax = canonical_type(syntax)
    if syntax in ("INTEGER", "Float"):
        return "FLOAT"
    if syntax in ("Unsigned32", "Counter32", "Counter64", "TimeTicks"):
        return "UNSIGNED"
    return "TEXT"


def open_string(payload: str) -> bool:
    match = TYPED.match(payload)
    if not match or not match[2].startswith('"'):
        return False
    quoted = False
    escaped = False
    for character in match[2]:
        if escaped:
            escaped = False
        elif character == "\\":
            escaped = True
        elif character == '"':
            quoted = not quoted
    return quoted


def parse_walk(text: str, csv_format: bool = False) -> WalkResult:
    result = WalkResult()
    seen: set[str] = set()

    def append(raw_oid, syntax, value, number, ok=True, elapsed=0.0):
        try:
            oid = walk_oid(raw_oid)
        except ValueError as error:
            result.warnings.append(f"Ligne {number} : {error}")
            return
        if (
            not ok
            or ABSENT.match(value.strip())
            or canonical_type(syntax).lower() in ("nosuchinstance", "nosuchobject", "endofmibview", "null")
        ):
            result.warnings.append(f"Ligne {number} : {oid}, aucune valeur exploitable.")
            return
        if oid in seen:
            result.warnings.append(f"Ligne {number} : OID {oid} dupliqué, première valeur conservée.")
            return
        seen.add(oid)
        result.values.append(SnmpValue(oid, canonical_type(syntax), value, elapsed))

    if csv_format:
        reader = csv.DictReader(io.StringIO(text.lstrip("\ufeff"), newline=""))
        if not reader.fieldnames or not {"oid", "type", "value"} <= set(reader.fieldnames):
            raise ValueError("CSV attendu : colonnes oid,type,value (export du diagnostic SNMP).")
        try:
            for row in reader:
                if any(row.get(name) is None for name in ("oid", "type", "value")):
                    result.warnings.append(f"Ligne {reader.line_num} : ligne CSV incomplète.")
                    continue
                if row.get("ok", "true").strip().lower() not in ("true", "1", "yes", "false", "0", "no"):
                    result.warnings.append(f"Ligne {reader.line_num} : état CSV invalide.")
                    continue
                try:
                    elapsed = float(row.get("elapsed_ms", "") or 0)
                except ValueError:
                    elapsed = 0.0
                append(
                    row["oid"],
                    row["type"],
                    row["value"],
                    reader.line_num,
                    row.get("ok", "true").strip().lower() in ("true", "1", "yes"),
                    elapsed,
                )
        except csv.Error as error:
            raise ValueError(f"CSV invalide : {error}") from error
        return result

    pending = None

    def flush(record):
        raw_oid, payload, number = record
        match = TYPED.match(payload)
        syntax, value = (match[1], match[2]) if match else ("Unknown", payload)
        append(raw_oid, syntax, value, number)

    for number, raw in enumerate(text.lstrip("\ufeff").splitlines(), 1):
        if not raw.strip() or raw.lstrip().startswith(("#", "--")):
            continue
        match = ASSIGNMENT.match(raw)
        # An indented line inside a quoted value may contain '=' itself.
        open_quote = pending and open_string(pending[1])
        if match and not open_quote:
            if pending:
                flush(pending)
            pending = (match[1], match[2], number)
        elif pending and (raw[0].isspace() or open_quote):
            pending = (pending[0], pending[1] + "\n" + raw.strip(), pending[2])
        else:
            if pending:
                flush(pending)
                pending = None
            result.warnings.append(f"Ligne {number} : format non reconnu (attendu : OID = TYPE: valeur).")
    if pending:
        flush(pending)
    return result


def read_walk(path: str) -> WalkResult:
    data = Path(path).read_bytes()
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = data.decode("cp1252")
    return parse_walk(text, csv_format=Path(path).suffix.lower() == ".csv")


def items_from_walk(values: list[SnmpValue], source: str) -> list[Item]:
    items = []
    seen: set[str] = set()
    for value in values:
        if (
            not value.ok
            or ABSENT.match(value.value.strip())
            or canonical_type(value.syntax).lower()
            in ("nosuchinstance", "nosuchobject", "endofmibview", "null")
        ):
            continue
        oid = walk_oid(value.oid)
        if oid in seen:
            continue
        seen.add(oid)
        obj = MibObject(
            name=f"OID {oid}",
            oid=oid,
            syntax=canonical_type(value.syntax),
            kind="instance",
            access="read-only",
            source=source,
            description="Instance issue d’un SNMP walk. OID complet conservé ; nom, type et unités à vérifier.",
        )
        items.append(
            Item(
                obj,
                selected=False,
                discovery=False,
                key=f"snmp.walk.{oid}",
                value_type=walk_value_type(value.syntax),
                tags="component:snmp-walk",
            )
        )
    return items
