from pathlib import Path

import pytest
from PySide6.QtCore import QSettings

from mibstudio.mib import parse_sources
from mibstudio.selftest import LocalAgent


@pytest.fixture
def mib():
    path = Path(__file__).parent / "fixtures" / "STUDIO-MIB.mib"
    return parse_sources({str(path): path.read_text(encoding="utf-8")})


@pytest.fixture(scope="session")
def agent():
    with LocalAgent() as server:
        yield server


@pytest.fixture
def window(qtbot, tmp_path, monkeypatch):
    from mibstudio import ui

    monkeypatch.setattr(
        ui, "QSettings", lambda *args: QSettings(str(tmp_path / "settings.ini"), QSettings.Format.IniFormat)
    )
    # Never open modal dialogs in regression tests.
    errors = []
    monkeypatch.setattr(ui.MainWindow, "error", lambda self, text: errors.append(text))
    widget = ui.MainWindow()
    widget.test_errors = errors

    def before_close(w):
        for job in list(w.jobs):
            job.cancel.set()
        qtbot.waitUntil(lambda: not w.jobs, timeout=10000)
        w.editor_dirty = False
        w.dirty = False

    qtbot.addWidget(widget, before_close_func=before_close)
    widget.show()
    yield widget
    for job in list(widget.jobs):
        job.cancel.set()
    qtbot.waitUntil(lambda: not widget.jobs, timeout=10000)
    widget.editor_dirty = False
    widget.dirty = False
