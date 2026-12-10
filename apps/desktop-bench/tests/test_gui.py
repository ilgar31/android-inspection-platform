"""Synthetic GUI acceptance; never physical hardware evidence."""

import json
import os
import threading
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from desktop_bench.adb.client import Device
from desktop_bench.application.bench import Bench, export_report
from desktop_bench.gui.app import Presenter, load_fonts
from desktop_bench.gui.window import Window, display
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMessageBox


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance() or QApplication([])
    load_fonts(app)
    return app


@pytest.fixture
def view(qapp, monkeypatch):
    b = Bench()
    monkeypatch.setattr(b, "refresh", lambda: None)
    w = Window()
    p = Presenter(w, b)
    w.show()
    qapp.processEvents()
    yield w, p, b
    p.timer.stop()
    b.shutdown()
    w.presenter = None
    w.close()


def device(state="device", serial="SYNTHETIC_1", transport=7):
    return Device(serial, state, "Test Android", "fixture", "fixture", transport)


def test_empty_state_does_not_enable_measurements(view):
    w, p, b = view
    assert not w.start.isEnabled() and not w.scan_button.isEnabled()
    assert w.pages.currentIndex() == 0
    assert "недоступны" in w.pages.widget(1).findChildren(type(w.notice))[-1].text()
    assert display(None) == "Нет данных" and display(False) == "Нет"


@pytest.mark.parametrize("state", ["unauthorized", "offline"])
def test_unready_phone_is_explained_and_cannot_start(view, state):
    w, p, b = view
    b.devices = [device(state)]
    p.select(0)
    w.consent.setChecked(True)
    w.render(b)
    assert not w.start.isEnabled() and not w.scan_button.isEnabled()
    assert "телефон" in w.device_note.text().lower()


def test_selection_changes_generation_and_discards_old_result(view):
    w, p, b = view
    b.devices = [device(), device(serial="SYNTHETIC_2", transport=8)]
    p.select(0)
    old = b.generation
    p.select(1)
    b.events.put((old, "scan", {"private": "stale"}, None))
    assert b.poll() == [] and b.scan is None
    assert b.selected.serial == "SYNTHETIC_2"


def test_slow_background_work_does_not_block_navigation_or_stop(view):
    w, p, b = view
    started = threading.Event()

    def work():
        started.set()
        b.cancel.wait(2)

    assert b.job("synthetic", work)
    assert started.wait(1)
    assert not b.job("duplicate", work)
    w.render(b)
    assert w.stop.isEnabled()
    w.nav[3].click()
    QTest.qWait(120)
    assert w.pages.currentIndex() == 3
    w.stop.click()
    assert b.cancel.is_set()
    until = time.monotonic() + 2
    while b.busy and time.monotonic() < until:
        QTest.qWait(20)
    assert not b.busy


def test_report_export_uses_validated_models_and_removes_cleanup_paths(tmp_path):
    root = Path(__file__).resolve().parents[3]
    report = json.loads(
        (root / "docs/progress/evidence/r2-core-01" / "final-wire-audit.json").read_text(
            "utf-8-sig"
        )
    )["report"]
    report["cleanup"]["path"] = "C:/Users/synthetic/private.json"
    report["cleanup"]["errors"] = ["C:/secret", "APK_CLEANUP_PENDING"]
    target = tmp_path / "report.json"
    export_report(target, None, report)
    raw = target.read_text("utf-8")
    assert "C:/" not in raw and '"token"' not in raw
    assert "APK_CLEANUP_PENDING" in raw
    with pytest.raises(ValueError, match="EXPORT_PRIVACY_FAILED"):
        export_report(target, None, report, [report["session_id"]])


def test_closed_controller_is_collected_once(view):
    w, p, b = view
    b.report = {"status": "COMPLETE", "cleanup": {"status": "COMPLETE"}, "attempts": []}
    w.render(b)
    assert w.export.isEnabled() and not w.finish.isEnabled()
    assert "завершена" in w.phone_action.text()


@pytest.mark.parametrize("size", [(1366, 768), (1100, 650), (910, 512)])
def test_actions_stay_in_window_at_supported_logical_sizes(view, size):
    w, p, b = view
    w.resize(*size)
    QTest.qWait(50)
    assert w.width() == size[0] and w.height() == size[1]
    assert w.stop.mapTo(w, w.stop.rect().bottomRight()).y() < w.height()
    assert w.finish.mapTo(w, w.finish.rect().bottomRight()).x() < w.width()


def test_close_cancels_worker_and_waits_for_completion(view, monkeypatch):
    w, p, b = view
    b.job("synthetic", lambda: b.cancel.wait(2))
    monkeypatch.setattr(QMessageBox, "question", lambda *a: QMessageBox.StandardButton.Yes)
    w.close()
    assert w.closing and b.cancel.is_set()
    until = time.monotonic() + 2
    while w.isVisible() and time.monotonic() < until:
        QTest.qWait(20)
    assert not w.isVisible() and b.closed


def test_new_session_needs_fresh_pc_consent(view):
    w, p, b = view
    w.consent.setChecked(True)
    report = {"status": "COMPLETE", "cleanup": {"status": "COMPLETE"}, "attempts": []}
    b.events.put((b.generation, "report", report, None))
    p.poll()
    assert not w.consent.isChecked() and not w.start.isEnabled()


def test_disconnected_refresh_preserves_report_but_disables_start(view):
    w, p, b = view
    b.devices = [device()]
    p.select(0)
    report = {"status": "INTERRUPTED", "cleanup": {"status": "PENDING"}, "attempts": []}
    b.report = report
    b.events.put((b.generation, "devices", ("35.0.2", []), None))
    p.poll()
    assert b.report == report and w.export.isEnabled()
    assert not w.start.isEnabled() and not w.recover.isEnabled()


def test_command_error_does_not_unlock_running_job(view):
    w, p, b = view
    b.busy = True
    b.events.put((b.generation, "command", None, "CONFLICTING_ACTION"))
    p.poll()
    assert b.busy and w.stop.isEnabled()
    b.busy = False


def test_errors_are_safe_and_measurements_explain_null(view):
    w, p, b = view
    b.events.put((b.generation, "apk", None, "APK_SIGNATURE_MISMATCH"))
    p.poll()
    assert "Подпись APK" in w.notice.text() and not w.start.isEnabled()
    assert "разрешения" in display(None, reason="permission_denied")


def test_export_rejects_private_nested_values(tmp_path):
    root = Path(__file__).resolve().parents[3]
    report = json.loads(
        (root / "docs/progress/evidence/r2-ui-01/gui-roundtrip-real.json").read_text("utf-8")
    )
    for path in ("C:/Users/private", "\\\\host\\private", "/home/private"):
        value = json.loads(json.dumps(report))
        value["attempts"][0]["result"]["metrics"][-1]["value"] = path
        with pytest.raises(ValueError):
            export_report(tmp_path / "private.json", None, value)
    assert not (tmp_path / "private.json").exists()
