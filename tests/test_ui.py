from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFileDialog

from mibstudio.snmp import SnmpValue
from mibstudio.template import load_project


def load_mib(window, mib):
    window.parsed(({"fixture.mib": Path("tests/fixtures/STUDIO-MIB.mib").read_text(encoding="utf-8")}, mib))


def find_row(window, name):
    return next(
        row
        for row in range(window.proxy.rowCount())
        if window.model.items[window.proxy.mapToSource(window.proxy.index(row, 0)).row()].obj.name == name
    )


def test_select_filter_edit_and_export(window, mib, qtbot, monkeypatch, tmp_path):
    load_mib(window, mib)
    assert window.model.rowCount() == 6
    window.search.setText("reading")
    assert window.proxy.rowCount() == 1
    window.check_visible(True)
    assert sum(i.selected for i in window.model.items) == 1
    window.table.setCurrentIndex(window.proxy.index(0, 1))
    window.editor_name.setText("Température de test")
    window.editor_name.textEdited.emit(window.editor_name.text())
    window.editor_delay.setText("30s")
    window.navigate(2)
    assert window.current_item.name == "Température de test"
    assert "Température de test" in window.preview.toPlainText()
    assert "30s" in window.preview.toPlainText()
    assert not window.test_errors
    path = tmp_path / "output.yaml"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *args: (str(path), ""))
    window.export_template()
    assert path.exists() and "Température de test" in path.read_text(encoding="utf-8")


def test_preserve_selection_across_filters_and_bulk_deselect(window, mib):
    load_mib(window, mib)
    window.check_visible(True)
    assert sum(i.selected for i in window.model.items) == 5  # excludes not-accessible index
    window.selected_filter.setChecked(True)
    assert window.proxy.rowCount() == 5
    window.check_visible(False)
    assert window.proxy.rowCount() == 0
    window.selected_filter.setChecked(False)
    assert window.proxy.rowCount() == 6


def test_auto_commit_when_changing_rows(window, mib):
    load_mib(window, mib)
    row = find_row(window, "reading")
    window.table.setCurrentIndex(window.proxy.index(row, 1))
    edited = window.current_item
    window.editor_name.setText("Renamed")
    window.editor_name.textEdited.emit("Renamed")
    row = find_row(window, "sensorState")
    window.table.setCurrentIndex(window.proxy.index(row, 1))
    assert edited.name == "Renamed"
    assert window.current_item.obj.name == "sensorState"
    assert window.editor_name.text() == "sensorState"
    assert not window.test_errors


def test_reimport_keeps_customizations_and_fixed_instances(window, mib):
    load_mib(window, mib)
    item = next(i for i in window.model.items if i.obj.name == "reading")
    item.name, item.selected, item.delay = "Custom", True, "2m"
    window.parsed((window.sources, mib))
    item = next(i for i in window.model.items if i.obj.name == "reading")
    assert item.name == "Custom" and item.selected and item.delay == "2m"
    # Match the fixture's table OID and materialize an instance.
    window.receive_value(SnmpValue("1.3.6.1.4.1.99999.1.1.2.7", "Integer", "1", 1))
    window.results_table.selectRow(0)
    window.use_instance()
    fixed = next(i for i in window.model.items if i.obj.name == "sensorState" and not i.discovery)
    assert fixed.index == "7" and fixed.selected
    window.parsed((window.sources, mib))
    assert any(i.obj.name == "sensorState" and not i.discovery and i.index == "7" for i in window.model.items)


def test_import_runs_in_background(window, qtbot):
    window.import_paths(["tests/fixtures/STUDIO-MIB.mib"])
    assert window.parsing
    qtbot.waitUntil(lambda: not window.parsing, timeout=10000)
    assert window.model.rowCount() == 6
    assert not window.test_errors


def test_snmp_worker_and_stop(window, agent, qtbot):
    window.host.setText("127.0.0.1")
    window.port.setValue(agent.port)
    window.start_snmp("walk", ["1.3.6.1.4.1.99999.1.1"])
    qtbot.waitUntil(lambda: window.snmp_job is None, timeout=10000)
    assert len(window.snmp_results) == 2
    assert window.results_model.rowCount() == 2
    assert window.connect_button.isEnabled() and not window.stop_button.isEnabled()
    assert "Terminé" in window.snmp_status.text()
    window.community.setText("wrong")
    window.timeout.setValue(20)
    window.start_snmp("get", ["1.3.6.1.2.1.1.1.0"])
    window.stop_snmp()
    qtbot.waitUntil(lambda: window.snmp_job is None, timeout=5000)
    assert "Annulé" in window.snmp_status.text()
    assert not window.test_errors


def test_save_and_open_portable_project(window, mib, tmp_path, monkeypatch):
    load_mib(window, mib)
    window.check_visible(True)
    window.community.setText("DO_NOT_SAVE")
    path = tmp_path / "saved.mibstudio.json"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *args: (str(path), ""))
    assert window.save_project_dialog()
    assert not window.dirty
    assert "DO_NOT_SAVE" not in path.read_text(encoding="utf-8")
    window.model.reset([])
    window.open_project_path(str(path))
    assert window.model.rowCount() == 6
    assert sum(i.selected for i in window.model.items) == 5
    assert not window.dirty
    assert len(load_project(str(path))[0]) == 6


def test_language_switch_preserves_user_fields(window, mib):
    load_mib(window, mib)
    window.language.setCurrentText("EN")
    assert window.import_button.text() == "+  Import MIB files"
    assert window.editor_mode.itemText(0) == "Automatic discovery"
    assert window.model.headerData(1, Qt.Orientation.Horizontal) == "Object"
    assert window.template_name.text() == "Mon équipement SNMP"
    window.language.setCurrentText("FR")
    assert window.import_button.text() == "+  Importer des MIB"


def test_checkbox_mouse_click(window, mib, qtbot):
    load_mib(window, mib)
    row = find_row(window, "reading")
    rect = window.table.visualRect(window.proxy.index(row, 0))
    qtbot.mouseClick(window.table.viewport(), Qt.MouseButton.LeftButton, pos=rect.center())
    item = next(i for i in window.model.items if i.obj.name == "reading")
    assert item.selected


def test_invalid_oid_keeps_editor_and_selection_consistent(window, mib):
    load_mib(window, mib)
    window.table.setCurrentIndex(window.proxy.index(find_row(window, "reading"), 1))
    original = window.current_item
    window.editor_oid.setText("invalid")
    window.editor_oid.textEdited.emit("invalid")
    window.table.setCurrentIndex(window.proxy.index(find_row(window, "sensorState"), 1))
    assert window.current_item is original
    highlighted = window.model.items[window.proxy.mapToSource(window.table.currentIndex()).row()]
    assert highlighted is original
    assert window.test_errors
    window.editor_oid.setText(original.oid)
    assert window.commit_editor()


def test_walk_file_import_selection_edit_export_without_mib(window, qtbot, tmp_path, monkeypatch):
    window.import_walk_path("tests/fixtures/device.walk")
    assert window.parsing
    qtbot.waitUntil(lambda: not window.parsing, timeout=10000)
    assert len(window.model.items) == 11 and not window.sources
    assert not any(item.selected for item in window.model.items)
    window.kind_filter.setCurrentIndex(4)
    assert window.proxy.rowCount() == 11
    window.check_visible(True)
    window.table.setCurrentIndex(window.proxy.index(0, 1))
    item = window.current_item
    window.editor_name.setText("Nom personnalisé sans MIB")
    window.editor_name.textEdited.emit(window.editor_name.text())
    window.navigate(2)
    assert window.refresh_preview()
    import yaml

    records = yaml.safe_load(window.preview_text)["zabbix_export"]["templates"][0]["items"]
    assert item.name == "Nom personnalisé sans MIB"
    assert {record["snmp_oid"] for record in records} == {obj.polling_oid() for obj in window.model.items}
    path = tmp_path / "walk.mibstudio.json"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *args: (str(path), ""))
    assert window.save_project_dialog()
    window.open_project_path(str(path))
    assert len(window.model.items) == 11 and not window.mib_warnings
    assert not window.test_errors


def test_live_walk_creates_items_without_mib_and_preserves_existing_edits(window, agent, qtbot):
    window.host.setText("127.0.0.1")
    window.port.setValue(agent.port)
    window.start_snmp("walk", ["1.3.6.1.4.1.99999.1.1"])
    qtbot.waitUntil(lambda: window.snmp_job is None, timeout=10000)
    window.add_walk_results()
    assert len(window.model.items) == 2 and all(item.selected for item in window.model.items)
    first = window.model.items[0]
    first.name = "Custom walk name"
    window.add_walk_results()
    assert len(window.model.items) == 2 and first.name == "Custom walk name"
    assert window.refresh_preview()
    assert "1.3.6.1.4.1.99999.1.1.1.0" not in window.preview_text
    assert not window.test_errors


def test_live_walk_selected_rows_only_and_invalid_values(window):
    window.receive_value(SnmpValue("1.3.6.1.2.1.1.1.0", "OctetString", "secret sample", 1))
    window.receive_value(SnmpValue("1.3.6.1.2.1.1.3.0", "TimeTicks", "42", 1))
    window.receive_value(SnmpValue("1.3.6.1.2.1.1.5.0", "NoSuchInstance", "", 1, False))
    window.results_table.selectRow(1)
    window.add_walk_results()
    assert len(window.model.items) == 1
    assert window.model.items[0].oid == "1.3.6.1.2.1.1.3.0"
    assert window.model.items[0].selected


def test_later_mib_import_preserves_walk_items(window, mib):
    from mibstudio.walk import parse_walk

    window.merge_walk(parse_walk('.1.3.6.1.2.1.1.5.0 = STRING: "router"'), "test.walk")
    item = window.model.items[0]
    item.name, item.selected = "My walk name", True
    load_mib(window, mib)
    assert item in window.model.items and item.name == "My walk name" and item.selected
    assert len(window.model.items) == 7


def test_repeated_walk_import_does_not_duplicate_mib_scalar(window, mib):
    from mibstudio.walk import parse_walk

    load_mib(window, mib)
    original = next(item for item in window.model.items if item.obj.name == "reading")
    original.name = "Keep this name"
    window.merge_walk(parse_walk(".1.3.6.1.4.1.99999.2.0 = INTEGER: 42"), "test.walk", selected=True)
    assert len(window.model.items) == 6 and original.selected
    assert original.name == "Keep this name"
    assert not window.test_errors


def test_remove_mib_keeps_walk_items_and_original_file(window, qtbot, tmp_path, monkeypatch):
    from mibstudio.walk import parse_walk

    path = "tests/fixtures/STUDIO-MIB.mib"
    window.import_paths([path])
    qtbot.waitUntil(lambda: not window.parsing, timeout=10000)
    window.merge_walk(parse_walk('.1.3.6.1.2.1.1.5.0 = STRING: "router"'), "test.walk", selected=True)
    walk = next(item for item in window.model.items if item.obj.kind == "instance")
    walk.name, walk.delay = "Custom walk measurement", "5m"
    qtbot.mouseClick(window.remove_mib_buttons[path], Qt.MouseButton.LeftButton)
    qtbot.waitUntil(lambda: not window.parsing, timeout=10000)
    assert window.sources == {} and window.remove_mib_buttons == {}
    assert window.model.items == [walk] and walk.selected and walk.delay == "5m"
    assert window.current_item is None
    assert not window.mib_warnings and window.dirty
    assert Path(path).exists()
    assert window.refresh_preview() and "Custom walk measurement" in window.preview_text
    saved = tmp_path / "removed.mibstudio.json"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *args: (str(saved), ""))
    assert window.save_project_dialog()
    window.open_project_path(str(saved))
    assert not window.sources and window.model.items[0].name == "Custom walk measurement"
    assert not window.test_errors


def test_remove_one_mib_preserves_remaining_customized_items(window, qtbot, tmp_path):
    other = tmp_path / "SECOND-MIB.mib"
    other.write_text(
        """SECOND-MIB DEFINITIONS ::= BEGIN
secondRoot OBJECT IDENTIFIER ::= { enterprises 12345 }
secondValue OBJECT-TYPE
 SYNTAX Integer32
 MAX-ACCESS read-only
 STATUS current
 DESCRIPTION "Example"
 ::= { secondRoot 1 }
END""",
        encoding="utf-8",
    )
    first = "tests/fixtures/STUDIO-MIB.mib"
    window.import_paths([first, str(other)])
    qtbot.waitUntil(lambda: not window.parsing, timeout=10000)
    item = next(i for i in window.model.items if i.obj.name == "secondValue")
    item.name, item.delay, item.selected = "Retain customization", "2m", True
    window.remove_mib(first)
    qtbot.waitUntil(lambda: not window.parsing, timeout=10000)
    assert list(window.sources) == [str(other)]
    assert list(window.remove_mib_buttons) == [str(other)]
    assert window.model.items == [item] and item.name == "Retain customization" and item.delay == "2m"
    assert window.refresh_preview()
    window.remove_mib(str(other))
    qtbot.waitUntil(lambda: not window.parsing, timeout=10000)
    assert not window.model.items and not window.sources and not window.mib_warnings
    assert window.sources_card.isHidden()
    assert not window.symbols_button.isEnabled()
    assert not window.test_errors


def test_removing_dependency_invalidates_stale_oids(window, qtbot, tmp_path):
    parent = tmp_path / "PARENT-MIB.mib"
    parent.write_text(
        """PARENT-MIB DEFINITIONS ::= BEGIN
vendorRoot OBJECT IDENTIFIER ::= { enterprises 54321 }
END""",
        encoding="utf-8",
    )
    child = tmp_path / "CHILD-MIB.mib"
    child.write_text(
        """CHILD-MIB DEFINITIONS ::= BEGIN
reading OBJECT-TYPE
 SYNTAX Integer32
 MAX-ACCESS read-only
 STATUS current
 DESCRIPTION "Example"
 ::= { vendorRoot 1 }
END""",
        encoding="utf-8",
    )
    window.import_paths([str(parent), str(child)])
    qtbot.waitUntil(lambda: not window.parsing, timeout=10000)
    item = window.model.items[0]
    item.selected = True
    assert item.polling_oid() == "1.3.6.1.4.1.54321.1.0"
    window.remove_mib(str(parent))
    qtbot.waitUntil(lambda: not window.parsing, timeout=10000)
    assert list(window.sources) == [str(child)]
    assert item.oid == "" and item.obj.unresolved == "vendorRoot"
    assert window.mib_warnings
    assert not window.refresh_preview()
    assert not window.test_errors


def test_scan_entry_point_opens_ip_form(window, qtbot):
    qtbot.mouseClick(window.scan_host_button, Qt.MouseButton.LeftButton)
    assert window.pages.currentIndex() == 1
    assert window.nav_group.checkedId() == 1
    assert window.query_oid.text() == "1.3.6.1"
    assert window.host.isVisible() and window.community.isVisible()
    assert window.snmp_job is None


def test_removing_mib_can_discard_invalid_edits_to_its_own_item(window, qtbot):
    path = "tests/fixtures/STUDIO-MIB.mib"
    window.import_paths([path])
    qtbot.waitUntil(lambda: not window.parsing, timeout=10000)
    window.table.setCurrentIndex(window.proxy.index(find_row(window, "reading"), 1))
    window.editor_oid.setText("invalid")
    window.editor_oid.textEdited.emit("invalid")
    window.remove_mib(path)
    qtbot.waitUntil(lambda: not window.parsing, timeout=10000)
    assert not window.sources and not window.model.items
    assert not window.test_errors


def test_first_response_updates_measure_table_and_preserves_pending_edits(window, mib, qtbot):
    load_mib(window, mib)
    row = find_row(window, "reading")
    window.table.setCurrentIndex(window.proxy.index(row, 1))
    item = window.current_item
    source_row = window.model.items.index(item)
    window.clean()
    window.editor_name.setText("Typing while scan runs")
    window.editor_name.textEdited.emit(window.editor_name.text())
    window.model.begin_observations([("walk", ["1.3.6.1.4.1.99999"])], "test host")
    with qtbot.waitSignal(window.model.dataChanged, timeout=1000):
        window.receive_value(SnmpValue(item.polling_oid(), "Integer", "123", 1))
    assert len(window.snmp_results) == 1  # fewer than the former 25-response refresh interval
    assert window.model.index(source_row, 5).data() == "123"
    assert window.model.index(source_row, 6).data() == "Disponible"
    assert window.model.index(source_row, 8).data() != "—"
    qtbot.waitUntil(lambda: "123" in window.live_detail_label.text(), timeout=1000)
    assert window.editor_name.text() == "Typing while scan runs"
    assert window.editor_dirty and window.current_item is item
    assert item.name == "reading"  # update did not force a commit or change the MIB metadata


def test_live_availability_filter_and_scan_values_do_not_dirty_project(window, mib, qtbot):
    load_mib(window, mib)
    window.clean()
    window.responding_filter.setChecked(True)
    assert window.proxy.rowCount() == 0
    item = next(item for item in window.model.items if item.obj.name == "reading")
    window.receive_value(SnmpValue(item.polling_oid(), "Integer", "1", 1))
    qtbot.waitUntil(lambda: window.proxy.rowCount() == 1, timeout=1000)
    assert not item.selected and not window.dirty
    window.model.begin_observations([("walk", ["1.3.6.1"])], "another host")
    qtbot.waitUntil(lambda: window.proxy.rowCount() == 0, timeout=1000)
    assert not window.dirty


def test_real_snmp_response_is_visible_before_job_finishes(window, mib, agent, qtbot, monkeypatch):
    import threading

    from mibstudio import ui

    load_mib(window, mib)
    release = threading.Event()
    original_query = ui.query

    async def delayed_query(config, oids, operation, emit, cancel, *args):
        def first_response(value):
            emit(value)
            if value.oid == "1.3.6.1.4.1.99999.2.0":
                release.wait(5)

        return await original_query(config, oids, operation, first_response, cancel, *args)

    monkeypatch.setattr(ui, "query", delayed_query)
    window.host.setText("127.0.0.1")
    window.port.setValue(agent.port)
    item = next(item for item in window.model.items if item.obj.name == "reading")
    row = window.model.items.index(item)
    window.clean()
    try:
        window.start_snmp("get", [item.polling_oid(), "1.3.6.1.2.1.1.1.0"])
        window.navigate(0)
        qtbot.waitUntil(lambda: window.model.index(row, 6).data() == "Disponible", timeout=3000)
        assert window.snmp_job is not None
        assert window.model.index(row, 5).data() == "4294967297"
        assert len(window.model.items) == 6 and len(window.snmp_results) == 1
        assert not window.dirty and not item.selected
        qtbot.waitUntil(lambda: "127.0.0.1" in window.live_label.text(), timeout=1000)
    finally:
        release.set()
    qtbot.waitUntil(lambda: window.snmp_job is None, timeout=5000)
    assert window.model.index(row, 6).data() == "Disponible"
    assert not window.test_errors


def test_live_values_survive_mib_reparse_but_are_not_saved(window, mib, tmp_path, qtbot, monkeypatch):
    load_mib(window, mib)
    item = next(item for item in window.model.items if item.obj.name == "reading")
    window.receive_value(SnmpValue(item.polling_oid(), "Integer", "SAMPLE_NOT_FOR_PROJECT", 1))
    load_mib(window, mib)
    row = next(row for row, item in enumerate(window.model.items) if item.obj.name == "reading")
    assert window.model.index(row, 5).data() == "SAMPLE_NOT_FOR_PROJECT"
    path = tmp_path / "project.json"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *args: (str(path), ""))
    assert window.save_project_dialog()
    assert "SAMPLE_NOT_FOR_PROJECT" not in path.read_text(encoding="utf-8")


def test_select_responding_replaces_entire_selection_despite_filters_and_exports_only_replies(window, mib):
    import yaml

    load_mib(window, mib)
    window.check_visible(True)
    items = {item.obj.name: item for item in window.model.items}
    items["reading"].name = "Custom temperature name"
    window.model.begin_observations([("walk", ["1.3.6.1"])], "test host")
    window.model.observe(SnmpValue(items["reading"].polling_oid(), "Integer", "42", 1))
    window.model.observe(SnmpValue(items["sensorState"].oid + ".7", "Integer", "1", 1))
    # Some devices return an index despite the MIB declaring it not-accessible.
    window.model.observe(SnmpValue(items["sensorIndex"].oid + ".7", "Integer", "7", 1))
    window.model.observe(SnmpValue(items["sensorEnergy"].oid + ".7", "NoSuchInstance", "absent", 1, False))
    window.model.live.finish()
    window.search.setText("sensorEnergy")  # responding rows are hidden from the table
    assert window.proxy.rowCount() == 1
    window.refresh_live_view()
    assert window.select_responding_button.isEnabled()
    window.select_responding_button.click()
    assert {item.obj.name for item in window.model.items if item.selected} == {"reading", "sensorState"}
    assert window.stats[1].text() == "2"
    assert items["reading"].name == "Custom temperature name" and window.dirty
    assert window.refresh_preview()
    template = yaml.safe_load(window.preview_text)["zabbix_export"]["templates"][0]
    assert [item["name"] for item in template["items"]] == ["Custom temperature name"]
    assert len(template["discovery_rules"]) == 1
    assert [item["key"] for item in template["discovery_rules"][0]["item_prototypes"]] == [
        "snmp.sensorstate[{#SNMPINDEX}]"
    ]
    assert not window.test_errors


def test_select_responding_waits_for_scan_end_and_preserves_selection_without_replies(window, mib):
    load_mib(window, mib)
    window.check_visible(True)
    original = [item.selected for item in window.model.items]
    window.clean()
    window.refresh_live_view()
    assert not window.select_responding_button.isEnabled()
    window.select_responding()
    assert [item.selected for item in window.model.items] == original and not window.dirty
    item = next(item for item in window.model.items if item.obj.name == "reading")
    window.model.begin_observations([("walk", ["1.3.6.1"])], "host A")
    window.model.observe(SnmpValue(item.polling_oid(), "Integer", "1", 1))
    window.refresh_live_view()
    assert not window.select_responding_button.isEnabled()
    window.select_responding()
    assert [item.selected for item in window.model.items] == original and not window.dirty
    window.model.live.finish("Annulé · résultats partiels")
    window.refresh_live_view()
    assert window.select_responding_button.isEnabled()
    window.select_responding_button.click()
    assert [item.obj.name for item in window.model.items if item.selected] == ["reading"]
    assert window.dirty
    window.clean()
    window.model.begin_observations([("walk", ["1.3.6.1"])], "host B")
    window.model.live.finish()
    window.refresh_live_view()
    assert not window.select_responding_button.isEnabled()
    window.select_responding()
    assert [item.obj.name for item in window.model.items if item.selected] == ["reading"]
    assert not window.dirty and not window.test_errors


def test_select_responding_handles_discovery_and_fixed_table_indexes(window, mib):
    from dataclasses import replace

    load_mib(window, mib)
    column = next(item for item in window.model.items if item.obj.name == "sensorState")
    fixed = replace(column, discovery=False, index="7")
    missing = replace(column, discovery=False, index="8", selected=True)
    window.model.reset([column, fixed, missing])
    window.model.begin_observations([("walk", [column.oid])], "test host")
    window.model.observe(SnmpValue(column.oid + ".7", "Integer", "1", 1))
    window.model.observe(SnmpValue(column.oid + ".8", "NoSuchInstance", "absent", 1, False))
    window.model.live.finish()
    window.select_responding()
    assert column.selected and fixed.selected and not missing.selected
    assert column.discovery and not fixed.discovery and fixed.index == "7"
    assert window.refresh_preview()
    window.clean()
    window.select_responding()  # applying the same selection again is idempotent
    assert not window.dirty and not window.test_errors


def test_select_responding_keeps_selection_if_pending_item_edit_is_invalid(window, mib):
    load_mib(window, mib)
    window.check_visible(True)
    item = next(item for item in window.model.items if item.obj.name == "reading")
    window.model.observe(SnmpValue(item.polling_oid(), "Integer", "1", 1))
    row = find_row(window, "reading")
    window.table.setCurrentIndex(window.proxy.index(row, 1))
    window.editor_oid.setText("invalid")
    window.editor_oid.textEdited.emit("invalid")
    original = [item.selected for item in window.model.items]
    window.select_responding()
    assert [item.selected for item in window.model.items] == original
    assert window.test_errors
    window.editor_oid.setText(item.oid)
    assert window.commit_editor()
