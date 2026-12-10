"""Owner-authorized real GUI roundtrip. No fake sensors, clicks only our Qt widgets.

Phone installation/consent still require the operator. File export destination is
chosen by this test harness; measurements and all session operations remain real.
"""

import argparse
import json
import sys
import time
from pathlib import Path

from desktop_bench.gui.app import Presenter, load_fonts
from desktop_bench.gui.window import Window
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--scenario", choices=["run", "manual", "cancel"], default="run")
args = parser.parse_args()
app = QApplication([])
load_fonts(app)
w = Window()
p = Presenter(w)
w.show()
if args.scenario == "manual":
    w.modes["battery.basic"].setCurrentIndex(1)
    w.modes["memory.basic"].setCurrentIndex(1)
elif args.scenario == "cancel":
    w.modes["memory.basic"].setCurrentIndex(1)
directory = Path("docs/progress/evidence/r2-ui-01")
directory.mkdir(parents=True, exist_ok=True)
stage = 0
started = time.monotonic()
observed = set()
cancelled = False


def capture(name):
    app.processEvents()
    w.grab().save(str(directory / (args.scenario + "-" + name + ".png")))


def tick():
    global stage, cancelled
    b = p.bench
    if time.monotonic() - started > 240:
        b.stop()
        capture("hardware-timeout")
        print("GUI_HARDWARE_TIMEOUT", flush=True)
        timer.stop()
        return
    if b.session:
        state = b.session.controller.snapshot.state
        if state not in observed:
            observed.add(state)
            print("GUI_STATE " + state, flush=True)
        if state == "AWAITING_CONSENT" and "capture" not in observed:
            observed.add("capture")
            capture("process-real")
        if (
            args.scenario == "cancel"
            and not cancelled
            and b.session.controller.snapshot.prompt_json
            and w.cancel_test.isEnabled()
        ):
            w.cancel_test.click()
            cancelled = True
    if stage == 0 and b.devices and not b.busy:
        w.devices.setCurrentIndex(1)
        capture("connected-real")
        w.scan_button.click()
        stage = 1
    elif stage == 1 and b.scan and not b.busy:
        capture("characteristics-real")
        w.navigate(1)
        w.check_apk.click()
        stage = 2
    elif stage == 2 and not b.busy:
        if "Core APK" not in w.notice.text():
            print("GUI_APK_CHECK_FAILED", flush=True)
            timer.stop()
            return
        w.consent.setChecked(True)
        w.start.click()
        stage = 3
    elif stage in (3, 4) and b.session:
        c = b.session.controller
        rows = c.records()
        if c.snapshot.state == "READY" and all(a.state == "FINISHED" for a in rows):
            if stage == 3:
                if args.scenario != "manual":
                    w.retry_buttons["battery.basic"].click()
                    stage = 4
                else:
                    stage = 4
            elif len(rows) == (2 if args.scenario == "manual" else 3):
                capture("results-real")
                w.tabs.setCurrentIndex(1)
                capture("attempt-history-real")
                w.finish.click()
                stage = 5
    elif stage == 5 and b.report and not b.busy:
        capture("final-real")
        (directory / ("gui-" + args.scenario + "-real.json")).write_text(
            json.dumps(b.report, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        b.export(directory / ("technical-export-" + args.scenario + "-real.json"))
        stage = 6
    elif stage == 6 and not b.busy:
        w.navigate(2)
        capture("settings-real")
        print(
            json.dumps(
                {
                    "status": b.report["status"],
                    "attempts": len(b.report["attempts"]),
                    "cleanup": b.report["cleanup"],
                    "export_exists": (
                        directory / ("technical-export-" + args.scenario + "-real.json")
                    ).exists(),
                }
            ),
            flush=True,
        )
        timer.stop()
        p.timer.stop()
        b.shutdown()
        w.presenter = None
        w.close()
        app.quit()


timer = QTimer()
timer.timeout.connect(tick)
timer.start(100)
sys.exit(app.exec())
