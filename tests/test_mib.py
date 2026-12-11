from pathlib import Path

import pytest

from mibstudio.mib import normalize_oid, parse_sources, read_sources


def test_fixture_resolution_and_table_classification(mib):
    objects = {o.name: o for o in mib.objects}
    assert len(objects) == 6
    assert not mib.warnings
    assert objects["reading"].oid == "1.3.6.1.4.1.99999.2"
    assert objects["reading"].scale == "0.1"
    assert objects["reading"].units == "°C"
    assert "-- sensor" in objects["reading"].description
    assert objects["reading"].kind == "scalar"
    assert objects["sensorState"].kind == "column"
    assert objects["sensorState"].enums == {"0": "off", "1": "on", "-1": "failed"}
    assert objects["sensorAlert"].oid.endswith(".99999.0.1")
    assert objects["sensorOld"].oid.endswith(".99999.0.2")
    assert "sensorTable" not in objects and "sensorEntry" not in objects


def test_missing_import_is_reported_without_guessing():
    source = """TEST DEFINITIONS ::= BEGIN
value OBJECT-TYPE
 SYNTAX Integer32
 MAX-ACCESS read-only
 STATUS current
 DESCRIPTION "Example"
 ::= { importedParent 7 }
END"""
    result = parse_sources({"device.mib": source})
    assert result.objects[0].oid == ""
    assert result.objects[0].unresolved == "importedParent"
    assert result.warnings
    fixed = parse_sources({"device.mib": source}, {"importedParent": "1.3.6.1.4.1.9999"})
    assert fixed.objects[0].oid == "1.3.6.1.4.1.9999.7"


def test_numeric_named_arcs_and_comments():
    source = """TEST DEFINITIONS ::= BEGIN
root OBJECT IDENTIFIER ::= { iso(1) org(3) dod(6) internet(1) private(4) enterprises(1) 1234 }
-- fake OBJECT-TYPE SYNTAX Integer32 ::= { root 8 }
item OBJECT-TYPE
 SYNTAX OCTET STRING (SIZE(0..255))
 ACCESS read-only
 STATUS mandatory
 DESCRIPTION "Quotes ""inside"". -- no comment."
 ::= { root 9 2 }
END"""
    result = parse_sources({"inline": source})
    assert len(result.objects) == 1
    assert result.objects[0].oid == "1.3.6.1.4.1.1234.9.2"
    assert '"inside"' in result.objects[0].description


@pytest.mark.parametrize("bad", ["", "1.x.2", "3.2.1", "1.40.1", "1.3.-1", "1.3.4294967296"])
def test_bad_oid(bad):
    with pytest.raises(ValueError):
        normalize_oid(bad)


def test_repository_mibs_if_available():
    paths = [str(p) for p in (Path("mikrotik.mib"), Path("BARCO-ME-DCP-MIB-ICMP.mib")) if p.exists()]
    if not paths:
        pytest.skip("User-supplied MIBs are optional")
    result = parse_sources(read_sources(paths))
    assert result.objects
    assert not any(not o.oid for o in result.objects)
    # A representative MikroTik row previously incorrectly exported with .0.
    for obj in result.objects:
        if obj.name == "mtxrWlRtabUptime":
            assert obj.kind == "column"
            assert obj.oid == "1.3.6.1.4.1.14988.1.1.1.2.1.11"
