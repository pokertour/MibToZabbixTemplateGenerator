"""Keep the working controls visible at common laptop resolutions."""

import pytest
from PySide6.QtCore import QPoint, QRect, Qt
from PySide6.QtWidgets import QScrollArea

from mibstudio.theme import DARK
from mibstudio.ui import ASSETS


@pytest.fixture
def compact_style(qapp):
    previous = qapp.styleSheet()
    qapp.setStyleSheet(DARK.replace("CHECK_ICON", (ASSETS / "check.svg").as_posix()))
    yield
    qapp.setStyleSheet(previous)


def contained(widget, parent):
    return parent.rect().contains(QRect(widget.mapTo(parent, QPoint(0, 0)), widget.size()))


@pytest.mark.parametrize("size", [(1366, 768), (1280, 720), (1080, 720)])
def test_laptop_layout_keeps_table_and_actions_visible(window, qtbot, compact_style, size):
    window.import_paths(["tests/fixtures/STUDIO-MIB.mib"])
    qtbot.waitUntil(lambda: not window.parsing, timeout=10000)
    window.details_toggle.setChecked(False)
    window.resize(*size)
    page = window.pages.widget(0)
    qtbot.waitUntil(lambda: contained(window.export_button, page), timeout=2000)
    assert not isinstance(page, QScrollArea)
    assert not window.editor_frame.isVisible()
    assert contained(window.scan_host_button, page)
    assert contained(window.select_responding_button, page)
    assert contained(window.table, page)
    assert window.table.viewport().height() >= 280
    assert window.table.viewport().height() // window.table.verticalHeader().defaultSectionSize() >= 10
    assert window.table.horizontalScrollBar().maximum() == 0
    # Extra metadata columns can be shown while still fitting the available width.
    window.column_actions[2].trigger()
    window.column_actions[4].trigger()
    qtbot.waitUntil(lambda: window.table.horizontalScrollBar().maximum() == 0, timeout=2000)
    assert not window.table.isColumnHidden(2) and not window.table.isColumnHidden(4)
    assert not window.test_errors


def test_detail_editor_opens_on_double_click_and_advanced_fields_stay_accessible(
    window, qtbot, compact_style
):
    window.import_paths(["tests/fixtures/STUDIO-MIB.mib"])
    qtbot.waitUntil(lambda: not window.parsing, timeout=10000)
    window.resize(1366, 768)
    window.details_toggle.setChecked(False)
    row = next(
        row for row in range(window.proxy.rowCount()) if window.proxy.index(row, 1).data() == "reading"
    )
    index = window.proxy.index(row, 1)
    window.table.setCurrentIndex(index)
    qtbot.mouseClick(
        window.table.viewport(), Qt.MouseButton.LeftButton, pos=window.table.visualRect(index).center()
    )
    qtbot.mouseDClick(
        window.table.viewport(), Qt.MouseButton.LeftButton, pos=window.table.visualRect(index).center()
    )
    qtbot.waitUntil(lambda: window.editor_frame.isVisible(), timeout=2000)
    assert window.editor_name.isVisible()
    assert not window.editor_mode.isVisible()  # scalar fields do not need table settings
    assert not window.editor_frame.findChildren(QScrollArea)
    assert contained(window.editor_apply, window.editor_frame)
    window.editor_delay.setText("30s")
    window.editor_delay.textEdited.emit("30s")
    window.editor_tabs.setCurrentIndex(1)
    assert window.editor_history.isVisible() and window.editor_desc.isVisible()
    window.editor_tags.setText("site:Paris")
    window.editor_tags.textEdited.emit("site:Paris")
    window.editor_apply.click()
    assert window.current_item.delay == "30s" and window.current_item.tags == "site:Paris"
    window.details_toggle.click()
    assert not window.editor_frame.isVisible()
    assert not window.test_errors


def test_scan_and_export_fit_the_laptop_window(window, qtbot, compact_style):
    window.resize(1280, 720)
    window.navigate(1)
    window.snmp_version.setCurrentText("3")
    page = window.pages.widget(1)
    qtbot.waitUntil(lambda: contained(window.results_table, page), timeout=2000)
    for control in [
        window.host,
        window.auth_password,
        window.priv_password,
        window.walk_button,
        window.add_walk_button,
        window.results_table,
    ]:
        assert contained(control, page)
    assert (
        window.results_table.viewport().height()
        >= 5 * window.results_table.verticalHeader().defaultSectionSize()
    )
    assert window.results_table.horizontalScrollBar().maximum() == 0
    window.navigate(2)
    page = window.pages.widget(2)
    qtbot.waitUntil(lambda: contained(window.preview, page), timeout=2000)
    assert contained(window.template_name, page) and contained(window.export_status, page)
    assert not window.test_errors
