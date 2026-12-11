"""Transient SNMP observations matched to MIB objects, independent of export settings."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime
from itertools import islice

from .mib import normalize_oid
from .snmp import SnmpValue
from .template import Item


@dataclass
class SeenValue:
    response: SnmpValue
    received_at: str


@dataclass
class RowObservation:
    values: dict[str, SeenValue] = field(default_factory=dict)
    available: int = 0
    updated_at: str = ""

    def apply(self, seen: SeenValue):
        previous = self.values.get(seen.response.oid)
        self.available += int(seen.response.ok) - int(previous.response.ok if previous else False)
        self.values[seen.response.oid] = seen
        self.updated_at = seen.received_at


class LiveScan:
    def __init__(self):
        self.items: list[Item] = []
        self.fixed = {}
        self.columns = {}
        self.rows: list[RowObservation] = []
        self.values: dict[str, SeenValue] = {}
        self.plan = []
        self.context = ""
        self.active = False
        self.outcome = ""

    def begin(self, plan, context, active=True):
        self.values.clear()
        self.plan = [(operation, [normalize_oid(oid) for oid in oids]) for operation, oids in plan]
        self.context = context
        self.active = active
        self.outcome = ""
        self.bind(self.items)

    def finish(self, outcome=""):
        self.active = False
        if outcome:
            self.outcome = outcome

    def bind(self, items):
        self.items = items
        self.rows = [RowObservation() for _ in items]
        fixed, columns = defaultdict(list), defaultdict(list)
        for row, item in enumerate(items):
            try:
                if item.obj.kind == "column" and item.discovery:
                    columns[normalize_oid(item.oid)].append(row)
                else:
                    fixed[item.polling_oid()].append(row)
            except ValueError:
                continue
        self.fixed, self.columns = dict(fixed), dict(columns)
        for seen in self.values.values():
            self._apply(seen)

    def _apply(self, seen):
        oid = seen.response.oid
        matches = set(self.fixed.get(oid, ()))
        # Match arc boundaries, including compound indexes. No O(N) row scan per packet.
        prefix = oid
        while "." in prefix:
            prefix = prefix.rsplit(".", 1)[0]
            matches.update(self.columns.get(prefix, ()))
        for row in matches:
            self.rows[row].apply(seen)
        return matches

    def observe(self, value: SnmpValue):
        oid = normalize_oid(value.oid)
        value = SnmpValue(oid, value.syntax, value.value, value.elapsed_ms, value.ok)
        seen = SeenValue(value, datetime.now().astimezone().strftime("%H:%M:%S"))
        self.values[oid] = seen
        return self._apply(seen)

    def covered(self, row):
        item = self.items[row]
        is_column = item.obj.kind == "column" and item.discovery
        try:
            oid = normalize_oid(item.oid) if is_column else item.polling_oid()
        except ValueError:
            return False
        for operation, targets in self.plan:
            for target in targets:
                if operation == "get":
                    if target == oid or (is_column and target.startswith(oid + ".")):
                        return True
                elif (
                    oid == target
                    or oid.startswith(target + ".")
                    or (is_column and target.startswith(oid + "."))
                ):
                    return True
        return False

    def state(self, row):
        item = self.items[row]
        observation = self.rows[row]
        if observation.available:
            return "Disponible"
        if item.obj.kind == "trap" or item.obj.access in (
            "not-accessible",
            "accessible-for-notify",
            "write-only",
        ):
            return "Non interrogeable"
        if not item.oid:
            return "OID à résoudre"
        if observation.values:
            return "Non observé" if item.obj.kind == "column" and item.discovery else "Absent"
        if self.covered(row):
            return "En attente" if self.active else "Non observé"
        return "Non testé"

    def value_text(self, row):
        observation = self.rows[row]
        if not observation.values:
            return "—"
        item = self.items[row]
        if item.obj.kind != "column" or not item.discovery:
            return next(iter(observation.values.values())).response.value[:200]
        samples = []
        for seen in islice((seen for seen in observation.values.values() if seen.response.ok), 2):
            index = seen.response.oid[len(item.oid.strip().lstrip(".")) + 1 :]
            samples.append(f"[{index}] {seen.response.value[:80]}")
        if observation.available > 2:
            samples.append("…")
        return " ; ".join(samples) or "—"

    def details(self, row):
        observation = self.rows[row]
        lines = [self.state(row)]
        if self.context:
            lines.append(self.context)
        if observation.updated_at:
            lines.append(f"Dernière réponse : {observation.updated_at}")
        for seen in islice(observation.values.values(), 12):
            lines.append(f"{seen.response.oid} = {seen.response.value[:240]}")
        if len(observation.values) > 12:
            lines.append(f"… {len(observation.values)} instances observées")
        if self.state(row) == "Non observé":
            lines.append("Aucune valeur correspondante retournée pendant ce scan.")
        return "\n".join(lines)
