from dataclasses import asdict, replace

from mibstudio.live import LiveScan
from mibstudio.mib import MibObject
from mibstudio.snmp import SnmpValue
from mibstudio.template import Item


def objects():
    scalar = Item(MibObject("counter", "1.3.6.1.4.1.99999.2", "Counter64"), selected=True)
    column = Item(MibObject("sensor", "1.3.6.1.4.1.99999.1.1", "Integer32", kind="column"))
    fixed = replace(column, discovery=False, index="1")
    other = replace(column, discovery=False, index="2")
    trap = Item(MibObject("alert", "1.3.6.1.4.1.99999.0.1", "Trap", kind="trap"))
    return [scalar, column, fixed, other, trap]


def test_scope_and_explicit_missing_value():
    items = objects()
    scan = LiveScan()
    scan.bind(items)
    scan.begin([("get", [items[0].polling_oid()])], "host A")
    assert scan.state(0) == "En attente"
    assert scan.state(1) == "Non testé"
    assert scan.state(4) == "Non interrogeable"
    scan.observe(SnmpValue(items[0].polling_oid(), "NoSuchInstance", "No Such Instance", 1, False))
    assert scan.state(0) == "Absent"
    scan.finish()
    assert scan.state(0) == "Absent" and scan.state(1) == "Non testé"


def test_live_matching_and_isolated_fixed_indexes():
    items = objects()
    scan = LiveScan()
    scan.bind(items)
    assert scan.observe(SnmpValue(items[0].polling_oid(), "Counter64", "4294967297", 1)) == {0}
    assert scan.value_text(0) == "4294967297"
    assert scan.observe(SnmpValue(items[1].oid + ".1", "Integer", "42", 1)) == {1, 2}
    assert scan.state(1) == scan.state(2) == "Disponible"
    assert scan.state(3) == "Non testé"
    scan.observe(SnmpValue(items[1].oid + ".2", "Integer", "-7", 1))
    assert scan.value_text(2) == "42" and scan.value_text(3) == "-7"
    assert scan.rows[1].available == 2
    assert "[1] 42" in scan.value_text(1) and "[2] -7" in scan.value_text(1)
    scan.observe(SnmpValue(items[1].oid + ".1", "Integer", "43", 1))
    assert scan.rows[1].available == 2 and scan.value_text(2) == "43"
    assert scan.observe(SnmpValue("1.3.6.1.4.1.99999.1.10.1", "Integer", "other column", 1)) == set()


def test_compound_indexes_and_missing_row_do_not_hide_other_instances():
    items = objects()
    scan = LiveScan()
    scan.bind(items)
    scan.observe(SnmpValue(items[1].oid + ".10.0.0.1", "Integer", "99", 1))
    assert "[10.0.0.1] 99" in scan.value_text(1)
    assert scan.rows[1].available == 1 and scan.rows[2].available == 0
    scan.observe(SnmpValue(items[1].oid + ".1", "NoSuchInstance", "absent", 1, False))
    assert scan.state(2) == "Absent"
    assert scan.state(1) == "Disponible"
    assert scan.rows[1].available == 1


def test_partial_scan_keeps_results_without_claiming_unseen_objects_are_absent():
    items = objects()
    scan = LiveScan()
    scan.bind(items)
    scan.begin([("walk", ["1.3.6.1.4.1.99999.1"])], "host A")
    scan.observe(SnmpValue(items[1].oid + ".1", "Integer", "42", 1))
    scan.finish("Annulé · résultats partiels")
    assert scan.state(0) == "Non testé"  # outside the scanned branch
    assert scan.state(1) == scan.state(2) == "Disponible"
    assert scan.state(3) == "Non observé"
    assert scan.outcome == "Annulé · résultats partiels"
    assert "Aucune valeur correspondante" in scan.details(3)


def test_new_host_scan_clears_previous_values_and_rebind_replays_matches():
    items = objects()
    scan = LiveScan()
    scan.observe(SnmpValue(items[0].polling_oid(), "Counter64", "from A", 1))
    scan.bind(items)  # loading a MIB after observing a host
    assert scan.value_text(0) == "from A"
    scan.begin([("walk", ["1.3.6.1"])], "host B")
    assert scan.value_text(0) == "—" and scan.state(0) == "En attente"
    assert scan.context == "host B" and not scan.values
    scan.observe(SnmpValue(items[1].oid + ".1", "Integer", "from B", 1))
    scan.bind([items[2]])  # remove other sources while retaining a matching fixed item
    assert scan.value_text(0) == "from B"
    assert len(scan.rows) == 1


def test_live_observations_do_not_change_template_settings():
    items = objects()
    before = [asdict(item) for item in items]
    scan = LiveScan()
    scan.bind(items)
    scan.begin([("walk", ["1.3.6.1"])], "host")
    for index in range(2000):
        scan.observe(SnmpValue(items[1].oid + "." + str(index), "Integer", str(index), 1))
    assert scan.rows[1].available == 2000
    scan.finish("Limite atteinte")
    assert [asdict(item) for item in items] == before
    assert len(scan.details(1)) < 5000  # bounded tooltip, even with large tables
