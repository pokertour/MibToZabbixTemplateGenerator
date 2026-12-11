"""Offline SMI reader. Never invent an OID when an imported symbol is missing."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

# Strings are consumed before comments so '--' in a DESCRIPTION is preserved.
LEXICAL = re.compile(r'"(?:[^"\\]|\\.|"")*"|--[^\n]*', re.S)
HEADER = re.compile(
    r"^\s*([A-Za-z][\w-]*)\s+(OBJECT\s+IDENTIFIER|OBJECT-TYPE|MODULE-IDENTITY|"
    r"OBJECT-IDENTITY|NOTIFICATION-TYPE|TRAP-TYPE|::=\s*TEXTUAL-CONVENTION)\b",
    re.M,
)
CLAUSES = r"UNITS|MAX-ACCESS|ACCESS|STATUS|DESCRIPTION|REFERENCE|INDEX|AUGMENTS|DEFVAL|::="
KNOWN_OIDS = {
    "iso": "1",
    "org": "1.3",
    "dod": "1.3.6",
    "internet": "1.3.6.1",
    "directory": "1.3.6.1.1",
    "mgmt": "1.3.6.1.2",
    "mib-2": "1.3.6.1.2.1",
    "transmission": "1.3.6.1.2.1.10",
    "experimental": "1.3.6.1.3",
    "private": "1.3.6.1.4",
    "enterprises": "1.3.6.1.4.1",
    "security": "1.3.6.1.5",
    "snmpV2": "1.3.6.1.6",
    "snmpModules": "1.3.6.1.6.3",
    "zeroDotZero": "0.0",
    "snmpTraps": "1.3.6.1.6.3.1.1.5",
}


def normalize_oid(value: str) -> str:
    value = value.strip().lstrip(".")
    if not re.fullmatch(r"\d+(?:\.\d+)+", value):
        raise ValueError(f"OID numérique invalide : {value or '(vide)'}")
    parts = [int(x) for x in value.split(".")]
    if (
        len(parts) > 128
        or parts[0] > 2
        or (parts[0] < 2 and parts[1] > 39)
        or any(x > 4294967295 for x in parts)
    ):
        raise ValueError(f"OID hors limites : {value}")
    return ".".join(map(str, parts))


def strip_comments(text: str) -> str:
    return LEXICAL.sub(lambda m: " " * len(m[0]) if m[0].startswith("--") else m[0], text)


def mask_strings(text: str) -> str:
    return LEXICAL.sub(lambda m: re.sub(r"[^\n]", " ", m[0]), text)


def quoted(body: str, clause: str) -> str:
    match = re.search(r"\b" + clause + r'\s+"((?:[^"\\]|\\.|"")*)"', body, re.S)
    return " ".join(match[1].replace('""', '"').replace('\\"', '"').split()) if match else ""


def syntax_of(body: str) -> str:
    match = re.search(r"\bSYNTAX\s+(.*?)(?=\b(?:" + CLAUSES + r")\b|::=|$)", body, re.S)
    return " ".join(match[1].split()) if match else ""


@dataclass
class MibObject:
    name: str
    oid: str
    syntax: str
    description: str = ""
    access: str = ""
    status: str = ""
    kind: str = "scalar"  # scalar, column, trap, instance (exact OID from a walk)
    parent: str = ""
    source: str = ""
    units: str = ""
    enums: dict[str, str] = field(default_factory=dict)
    scale: str = ""
    unresolved: str = ""


@dataclass
class ParseResult:
    objects: list[MibObject]
    warnings: list[str]
    symbols: dict[str, str]


@dataclass
class Definition:
    name: str
    kind: str
    body: str
    assignment: str
    source: str


def parse_sources(sources: dict[str, str], overrides: dict[str, str] | None = None) -> ParseResult:
    definitions: dict[str, Definition] = {}
    symbols = dict(KNOWN_OIDS)
    warnings: list[str] = []
    hints: dict[str, str] = {}
    for source, raw in sources.items():
        text = strip_comments(raw)
        starts = list(HEADER.finditer(mask_strings(text)))
        for i, match in enumerate(starts):
            name, kind = match[1], " ".join(match[2].split())
            body = text[match.end() : starts[i + 1].start() if i + 1 < len(starts) else len(text)]
            assignment = re.search(r"::=\s*(\{[^}]*\}|\d+)", mask_strings(body), re.S)
            if name in definitions and definitions[name].body != body:
                warnings.append(f"{name} : définition dupliquée ({source}), dernière définition utilisée.")
            definitions[name] = Definition(name, kind, body, assignment[1] if assignment else "", source)
        for oid, name in re.findall(r"--\s*(\.?\d+(?:\.\d+)+)\s*\n\s*([\w-]+)", raw):
            try:
                hints[name] = normalize_oid(oid)
            except ValueError:
                pass
    symbols.update(hints)
    symbols.update({name: normalize_oid(value) for name, value in (overrides or {}).items()})

    def resolve(assignment: str) -> str:
        tokens = re.findall(r"[\w-]+(?:\(\d+\))?", assignment)
        parts: list[str] = []
        for token in tokens:
            named = re.fullmatch(r"[\w-]+\((\d+)\)", token)
            if token.isdigit():
                parts.append(str(int(token)))
            elif named:
                parts.append(named[1])
            elif not parts and token in symbols:
                parts.extend(symbols[token].split("."))
            else:
                return ""
        try:
            return normalize_oid(".".join(parts))
        except ValueError:
            return ""

    pending = {name: d for name, d in definitions.items() if not d.kind.startswith("::=")}
    while pending:
        progress = False
        for name, definition in list(pending.items()):
            if name in symbols:
                del pending[name]
                progress = True
                continue
            if definition.kind == "TRAP-TYPE":
                enterprise = re.search(r"\bENTERPRISE\s+([\w-]+)", definition.body)
                oid = (
                    symbols[enterprise[1]] + ".0." + definition.assignment
                    if enterprise and enterprise[1] in symbols and definition.assignment.isdigit()
                    else ""
                )
            else:
                oid = resolve(definition.assignment)
            if oid:
                symbols[name] = oid
                del pending[name]
                progress = True
        if not progress:
            break

    aliases = {name: d for name, d in definitions.items() if d.kind.startswith("::=")}

    def type_info(syntax: str) -> tuple[str, str, dict[str, str]]:
        expanded, scale, seen = syntax, "", set()
        current = syntax
        while current:
            token = current.split()[0]
            if token not in aliases or token in seen:
                break
            seen.add(token)
            definition = aliases[token]
            hint = quoted(definition.body, "DISPLAY-HINT")
            decimal = re.fullmatch(r"d-(\d+)", hint)
            if decimal and int(decimal[1]) <= 12:
                scale = str(10 ** -int(decimal[1]))
            current = syntax_of(definition.body)
            expanded += " " + current
        enums = (
            {value: label for label, value in re.findall(r"([\w-]+)\s*\(\s*(-?\d+)\s*\)", expanded)}
            if "{" in expanded
            else {}
        )
        return expanded, scale, enums

    objects: list[MibObject] = []
    for name, definition in definitions.items():
        if definition.kind not in ("OBJECT-TYPE", "NOTIFICATION-TYPE", "TRAP-TYPE"):
            continue
        body = definition.body
        syntax = syntax_of(body)
        masked = mask_strings(body)
        access = re.search(r"\b(?:MAX-ACCESS|ACCESS)\s+([\w-]+)", masked)
        status = re.search(r"\bSTATUS\s+([\w-]+)", masked)
        parent = re.search(r"\{\s*([\w-]+)", definition.assignment)
        parent_name = parent[1] if parent else ""
        parent_def = definitions.get(parent_name)
        is_row = bool(re.search(r"\b(?:INDEX|AUGMENTS)\s*\{", masked))
        if definition.kind == "OBJECT-TYPE":
            if is_row or syntax.startswith("SEQUENCE OF"):
                continue
            kind = (
                "column"
                if parent_def and re.search(r"\b(?:INDEX|AUGMENTS)\s*\{", mask_strings(parent_def.body))
                else "scalar"
            )
        else:
            kind, syntax = "trap", "Trap"
        expanded, scale, enums = type_info(syntax)
        # Store the base type as well as the convention for reliable value typing.
        if expanded != syntax:
            syntax = expanded
        unresolved = "" if name in symbols else (parent_name or "ENTERPRISE")
        if unresolved:
            warnings.append(
                f"{name} : OID non résolu (parent {unresolved}). Charger la MIB dépendante ou définir ce symbole."
            )
        objects.append(
            MibObject(
                name=name,
                oid=symbols.get(name, ""),
                syntax=syntax,
                description=quoted(body, "DESCRIPTION"),
                access=access[1] if access else "",
                status=status[1] if status else "",
                kind=kind,
                parent=parent_name,
                source=Path(definition.source).name,
                units=quoted(body, "UNITS"),
                enums=enums,
                scale=scale,
                unresolved=unresolved,
            )
        )
    if not objects:
        warnings.append("Aucun OBJECT-TYPE, NOTIFICATION-TYPE ou TRAP-TYPE trouvé.")
    return ParseResult(objects, warnings, symbols)


def read_sources(paths: list[str]) -> dict[str, str]:
    result = {}
    for path in paths:
        data = Path(path).read_bytes()
        try:
            result[path] = data.decode("utf-8-sig")
        except UnicodeDecodeError:
            result[path] = data.decode("cp1252")
    return result
