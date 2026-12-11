"""Loopback-only diagnostic for source and frozen distributions."""

from __future__ import annotations

import asyncio
import json
import threading
from pathlib import Path

from .snmp import SnmpConfig, query


class LocalAgent:
    """Deterministic local SNMP responder used by automated integration checks."""

    def __init__(self, ipv6=False):
        self.ipv6 = ipv6
        self.ready = threading.Event()
        self.error = None
        self.loop = None
        self.engine = None
        self.port = None
        self.thread = threading.Thread(target=self._run, daemon=True)

    def _run(self):
        from pysnmp.carrier.asyncio.dgram import udp, udp6
        from pysnmp.entity import config, engine
        from pysnmp.entity.rfc3413 import cmdrsp, context
        from pysnmp.proto import rfc1902, rfc1905

        self.loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self.loop)
        try:
            self.engine = engine.SnmpEngine()
            module = udp6 if self.ipv6 else udp
            transport_class = module.Udp6Transport if self.ipv6 else module.UdpTransport
            transport = transport_class().open_server_mode(("::1" if self.ipv6 else "127.0.0.1", 0))
            config.add_transport(self.engine, module.DOMAIN_NAME, transport)
            self.loop.run_until_complete(transport._lport)
            self.port = transport.transport.get_extra_info("sockname")[1]
            config.add_v1_system(self.engine, "test-area", "public")
            config.add_v3_user(self.engine, "test-none")
            config.add_v3_user(self.engine, "test-auth", config.USM_AUTH_HMAC192_SHA256, "authpass123")
            config.add_v3_user(
                self.engine,
                "test-priv",
                config.USM_AUTH_HMAC192_SHA256,
                "authpass123",
                config.USM_PRIV_CFB128_AES,
                "privpass123",
            )
            for version in (1, 2):
                config.add_vacm_user(self.engine, version, "test-area", "noAuthNoPriv", (1, 3, 6))
            for name, level in (
                ("test-none", "noAuthNoPriv"),
                ("test-auth", "authNoPriv"),
                ("test-priv", "authPriv"),
            ):
                config.add_vacm_user(self.engine, 3, name, level, (1, 3, 6))
            data = {
                (1, 3, 6, 1, 2, 1, 1, 1, 0): rfc1902.OctetString("MIB Studio loopback agent"),
                (1, 3, 6, 1, 2, 1, 1, 3, 0): rfc1902.TimeTicks(123456),
                (1, 3, 6, 1, 2, 1, 1, 5, 0): rfc1902.OctetString("studio-test"),
                (1, 3, 6, 1, 4, 1, 99999, 1, 1, 1): rfc1902.Integer32(42),
                (1, 3, 6, 1, 4, 1, 99999, 1, 1, 2): rfc1902.Integer32(-7),
                (1, 3, 6, 1, 4, 1, 99999, 2, 0): rfc1902.Counter64(4294967297),
            }

            class Instrumentation:
                def read_variables(self, *bindings, **kwargs):
                    return [
                        (name, data.get(tuple(name), rfc1905.NoSuchInstance(""))) for name, value in bindings
                    ]

                def read_next_variables(self, *bindings, **kwargs):
                    result = []
                    for name, value in bindings:
                        successor = next((oid for oid in sorted(data) if oid > tuple(name)), None)
                        result.append(
                            (rfc1902.ObjectName(successor), data[successor])
                            if successor
                            else (name, rfc1905.EndOfMibView(""))
                        )
                    return result

            snmp_context = context.SnmpContext(self.engine)
            snmp_context.unregister_context_name(b"")
            snmp_context.register_context_name(b"", Instrumentation())
            responders = [
                cmdrsp.GetCommandResponder(self.engine, snmp_context),
                cmdrsp.NextCommandResponder(self.engine, snmp_context),
            ]
            self.ready.set()
            self.loop.run_forever()
            for responder in responders:
                responder.close(self.engine)
        except Exception as error:
            self.error = error
            self.ready.set()
        finally:
            if self.engine:
                self.engine.close_dispatcher()
            pending = asyncio.all_tasks(self.loop)
            for task in pending:
                task.cancel()
            if pending:
                self.loop.run_until_complete(asyncio.gather(*pending, return_exceptions=True))
            self.loop.close()

    def __enter__(self):
        self.thread.start()
        if not self.ready.wait(15):
            raise TimeoutError("Local SNMP agent did not start.")
        if self.error:
            raise self.error
        return self

    def __exit__(self, *args):
        self.loop.call_soon_threadsafe(self.loop.stop)
        self.thread.join(10)
        if self.thread.is_alive():
            raise TimeoutError("Local SNMP agent did not stop.")


def run_self_test(output_path: str) -> int:
    """Write a report even with --windowed on Windows (where stdout is None)."""
    report = {"ok": False, "checks": []}
    try:
        from PySide6.QtWidgets import QApplication

        from .mib import MibObject
        from .template import Item, TemplateConfig, export_yaml
        from .ui import MainWindow
        from .walk import items_from_walk, parse_walk

        with LocalAgent() as agent:
            cases = [SnmpConfig("127.0.0.1", port=agent.port, version=version) for version in ("1", "2c")]
            cases.extend(
                [
                    SnmpConfig("127.0.0.1", port=agent.port, version="3", username="test-none"),
                    SnmpConfig(
                        "127.0.0.1",
                        port=agent.port,
                        version="3",
                        username="test-auth",
                        security="authNoPriv",
                        auth_password="authpass123",
                    ),
                    SnmpConfig(
                        "127.0.0.1",
                        port=agent.port,
                        version="3",
                        username="test-priv",
                        security="authPriv",
                        auth_password="authpass123",
                        priv_password="privpass123",
                    ),
                ]
            )
            for config in cases:
                values = []
                asyncio.run(query(config, ["1.3.6.1.2.1.1.1.0"], "get", values.append, threading.Event()))
                if len(values) != 1 or values[0].value != "MIB Studio loopback agent":
                    raise AssertionError(f"Unexpected GET reply for {config.version} / {config.security}")
                report["checks"].append(f"SNMP {config.version} {config.security} GET")
            values = []
            asyncio.run(query(cases[1], ["1.3.6.1.4.1.99999.1.1"], "walk", values.append, threading.Event()))
            if [value.value for value in values] != ["42", "-7"]:
                raise AssertionError("WALK values or subtree bounds are invalid")
            report["checks"].append("WALK subtree bounds")
            walk_items = items_from_walk(values, "Self-test walk")
            for item in walk_items:
                item.selected = True
            from .template import build_template

            records = build_template(walk_items, TemplateConfig())["zabbix_export"]["templates"][0]["items"]
            if [record["snmp_oid"] for record in records] != [value.oid for value in values]:
                raise AssertionError("Walk-only export changed instance OIDs")
            parsed = parse_walk('.1.3.6.1.2.1.1.5.0 = STRING: "test"')
            if len(items_from_walk(parsed.values, "pasted")) != 1:
                raise AssertionError("Walk text import failed")
            report["checks"].append("WALK to Zabbix without MIB and numeric dump import")
        obj = MibObject("test", "1.3.6.1.4.1.99999.2", "Counter64")
        export_yaml([Item(obj, selected=True)], TemplateConfig())
        report["checks"].append("Zabbix YAML export")
        app = QApplication.instance() or QApplication([])
        window = MainWindow()
        window.model.reset([Item(obj)])
        window.model.begin_observations([("get", [obj.oid + ".0"])], "Loopback self-test")
        from .snmp import SnmpValue

        window.receive_value(SnmpValue(obj.oid + ".0", "Counter64", "4294967297", 1))
        if window.model.index(0, 5).data() != "4294967297" or window.model.live.state(0) != "Disponible":
            raise AssertionError("The measure table did not update on the first SNMP response")
        window.model.live.finish()
        report["checks"].append("Immediate MIB table update on first response")
        window.refresh_live_view()
        window.select_responding_button.click()
        if not window.model.items[0].selected:
            raise AssertionError("The responding-measurements button did not check the available item")
        report["checks"].append("Select responding measurements for Zabbix export")
        window.show()
        window.resize(1280, 720)
        app.processEvents()
        if window.table.horizontalScrollBar().maximum() != 0:
            raise AssertionError("The compact measurement table requires horizontal scrolling")
        if window.table.viewport().height() < 280:
            raise AssertionError("The compact table has insufficient space on a laptop screen")
        report["checks"].append("Compact table fits a 1280x720 viewport")
        window.dirty = False
        window.close()
        report["checks"].append("Qt GUI startup")
        report["ok"] = True
    except Exception as error:
        report["error"] = f"{type(error).__name__}: {error}"
    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    Path(output_path).write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    return 0 if report["ok"] else 1
