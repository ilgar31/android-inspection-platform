"""Physical GUI USB recovery / close acceptance. No mock sensor/device data."""

import argparse
import json
import sys
import time
from pathlib import Path

from desktop_bench.gui.app import Presenter, load_fonts
from desktop_bench.gui.window import Window
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication, QMessageBox

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("scenario", choices=["usb", "close", "stop"])
args = parser.parse_args()
app = QApplication([])
load_fonts(app)
w = Window()
p = Presenter(w)
w.show()
w.modes["memory.basic"].setCurrentIndex(1)
directory = Path("docs/progress/evidence/r2-ui-01")
directory.mkdir(parents=True, exist_ok=True)
stage = 0
started = time.monotonic()
last_refresh = 0.0
close_started = None
harness_ok = False


def capture(name):
    app.processEvents()
    w.grab().save(str(directory / (args.scenario + "-" + name + ".png")))


def accept_dialog():
    modal = app.activeModalWidget()
    if isinstance(modal, QMessageBox):
        modal.button(QMessageBox.StandardButton.Yes).click()


def end():
    timer.stop()
    p.timer.stop()
    p.bench.shutdown()
    w.presenter = None
    w.close()
    app.quit()


def tick():
    global stage, last_refresh, close_started, harness_ok
    b = p.bench
    if time.monotonic() - started > 240 and stage != 99:
        b.stop()
        stage = 99
    if stage == 99 and not b.session and not b.busy:
        print("INTERRUPTION_HARNESS_TIMEOUT", flush=True)
        end()
        return
    if stage == 0 and b.devices and not b.busy:
        w.devices.setCurrentIndex(1)
        w.navigate(1)
        w.check_apk.click()
        stage = 1
    elif stage == 1 and not b.busy:
        if "Core APK" not in w.notice.text():
            print("APK_PREFLIGHT_FAILED", flush=True)
            end()
            return
        w.consent.setChecked(True)
        w.start.click()
        stage = 2
    elif stage == 2 and b.session:
        s = b.session.controller.snapshot
        if args.scenario == "close" and s.state == "AWAITING_CONSENT":
            capture("active-before-close-real")
            close_started = time.monotonic()
            stage = 9
            QTimer.singleShot(100, accept_dialog)
            w.close()
        elif args.scenario == "usb" and s.prompt_json:
            capture("awaiting-usb-real")
            print("GUI_USB_READY", flush=True)
            stage = 3
        elif args.scenario == "stop" and s.prompt_json and w.stop.isEnabled():
            capture("active-before-stop-real")
            w.stop.click()
            stage = 8
    elif stage == 8 and b.report and not b.busy:
        harness_ok = (
            b.report["status"] == "CANCELLED" and b.report["cleanup"]["status"] == "COMPLETE"
        )
        result = {"kind": "PHYSICAL_GUI_STOP", "report": b.report}
        (directory / "gui-stop-real.json").write_text(
            json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        capture("final-real")
        print(
            json.dumps({"status": b.report["status"], "cleanup": b.report["cleanup"]}), flush=True
        )
        end()
    elif stage == 3 and b.report and not b.busy:
        (directory / "gui-usb-loss-real.json").write_text(
            json.dumps(b.report, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        capture("pending-cleanup-real")
        w.navigate(0)
        w.refresh.click()
        stage = 4
    elif stage == 4 and not b.busy and not b.devices:
        capture("no-phone-real")
        print("GUI_RECONNECT_READY", flush=True)
        stage = 5
    elif stage == 5:
        if b.devices and not b.busy and w.recover.isEnabled():
            QTimer.singleShot(100, accept_dialog)
            w.recover.click()
            stage = 6
        elif not b.busy and time.monotonic() - last_refresh > 2:
            w.refresh.click()
            last_refresh = time.monotonic()
    elif stage == 6 and not b.busy:
        harness_ok = bool(b.last_cleanup) and all(r["status"] == "COMPLETE" for r in b.last_cleanup)
        result = {"kind": "PHYSICAL_GUI_RECOVERY", "cleanup": b.last_cleanup}
        (directory / "gui-usb-recovery-real.json").write_text(
            json.dumps(result, indent=2), encoding="utf-8"
        )
        capture("recovery-real")
        print(json.dumps(result), flush=True)
        end()


timer = QTimer()
timer.timeout.connect(tick)
timer.start(100)
code = app.exec()
if args.scenario == "close":
    result = {
        "kind": "PHYSICAL_GUI_CLOSE",
        "elapsed_s": time.monotonic() - close_started if close_started else None,
        "window_closed": not w.isVisible(),
        "report": p.bench.report,
    }
    (directory / "gui-close-real.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(
        json.dumps(
            {
                "window_closed": result["window_closed"],
                "elapsed_s": result["elapsed_s"],
                "cleanup": (result["report"] or {}).get("cleanup"),
            }
        ),
        flush=True,
    )
    harness_ok = (
        result["window_closed"]
        and result["elapsed_s"] is not None
        and result["elapsed_s"] < 60
        and (result["report"] or {}).get("cleanup", {}).get("status") == "COMPLETE"
        and all(a["result"] is None for a in (result["report"] or {}).get("attempts", []))
    )
sys.exit(code if harness_ok else 1)
