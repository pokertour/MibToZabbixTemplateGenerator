"""Import generated templates into a disposable local Zabbix 7.0 test instance.

Usage: python scripts/verify_zabbix.py http://127.0.0.1:PORT/api_jsonrpc.php
Uses the default credentials of a fresh test database. Never point at production.
"""

import json
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from mibstudio.mib import parse_sources, read_sources
from mibstudio.template import Item, TemplateConfig, export_yaml
from mibstudio.walk import items_from_walk, read_walk

url = sys.argv[1]
if not url.startswith(("http://127.0.0.1:", "http://localhost:")):
    raise SystemExit("Only a disposable loopback test instance is accepted.")
token = None


def call(method, params):
    body = {"jsonrpc": "2.0", "method": method, "params": params, "id": 1}
    if token:
        body["auth"] = token
    request = urllib.request.Request(
        url, data=json.dumps(body).encode(), headers={"Content-Type": "application/json-rpc"}
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        data = json.load(response)
    if "error" in data:
        raise RuntimeError(json.dumps(data["error"], ensure_ascii=False))
    return data["result"]


token = call("user.login", {"username": "Admin", "password": "zabbix"})
paths = ["tests/fixtures/STUDIO-MIB.mib"]
paths += [p for p in ["mikrotik.mib", "BARCO-ME-DCP-MIB-ICMP.mib"] if Path(p).exists()]
objects = parse_sources(read_sources(paths)).objects
rules = {
    "templates": {"createMissing": True, "updateExisting": True},
    "template_groups": {"createMissing": True},
    "items": {"createMissing": True, "updateExisting": True},
    "discoveryRules": {"createMissing": True, "updateExisting": True},
    "valueMaps": {"createMissing": True, "updateExisting": True},
}
for version in ["6.0", "7.0"]:
    items = [
        Item(o, selected=True)
        for o in objects
        if o.access not in ("not-accessible", "accessible-for-notify", "write-only")
    ]
    content = export_yaml(items, TemplateConfig(name="MIB Studio integration " + version, version=version))
    result = call("configuration.import", {"format": "yaml", "source": content, "rules": rules})
    print(f"Zabbix {version} export imported into 7.0: {result}; {len(items)} objects")
    # Idempotence: import the same model again with deterministic UUIDs.
    assert call("configuration.import", {"format": "yaml", "source": content, "rules": rules}) is True
for version in ["6.0", "7.0"]:
    items = items_from_walk(read_walk("tests/fixtures/device.walk").values, "device.walk")
    for item in items:
        item.selected = True
    content = export_yaml(items, TemplateConfig(name="MIB-free walk integration " + version, version=version))
    assert call("configuration.import", {"format": "yaml", "source": content, "rules": rules}) is True
    assert call("configuration.import", {"format": "yaml", "source": content, "rules": rules}) is True
    print(f"MIB-free walk {version}: imported and reimported; {len(items)} exact instance OIDs")
print("Import and reimport verified.")
call("user.logout", [])
