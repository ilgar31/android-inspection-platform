"""Headless Bench workflows. No Qt imports, no transport logic in views."""

import copy
import json
import os
import queue
import re
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from inspection_contracts.core_bridge import CoreReport
from inspection_contracts.device_snapshot import DeviceSnapshot

from desktop_bench.adb.client import AdbClient, find_adb
from desktop_bench.adb.process import ProcessRunner
from desktop_bench.adb.scan import scan_device
from desktop_bench.android_bridge.apk import Artifact, PackageOps, Tools
from desktop_bench.android_bridge.core_session import DiagnosticSession
from desktop_bench.android_bridge.release import DevelopmentIdentity
from desktop_bench.android_bridge.session import cleanup_receipt, receipt_directory


def settings_path():
    return (
        Path(os.environ.get("LOCALAPPDATA", Path.home())) / "AndroidInspectionBench/settings.json"
    )


def default_apk():
    root = Path(__file__).resolve()
    for parent in root.parents:
        candidate = parent / (
            "apps/android-diagnostics/release-experiment/build/outputs/apk/"
            "core/release/release-experiment-core-release.apk"
        )
        if candidate.is_file():
            return str(candidate)
    return ""


def load_settings():
    defaults = {"apk": default_apk(), "adb": "", "theme": "light"}
    try:
        value = json.loads(settings_path().read_text("utf-8"))
        defaults.update({k: v for k, v in value.items() if k in defaults and isinstance(v, str)})
    except (OSError, ValueError, TypeError, AttributeError):
        pass
    return defaults


def save_settings(value):
    path = settings_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")
    os.replace(temporary, path)


def export_report(path, scan, report, secrets=(), recovery=None):
    value = {
        "schema_version": "1.0.0",
        "kind": "bench.technical",
        "device_snapshot": DeviceSnapshot.model_validate(scan).model_dump() if scan else None,
        "session": CoreReport.model_validate(report).model_dump(),
    }
    # Cleanup is local bookkeeping, never expose arbitrary exception/path dictionaries.
    cleanup = value["session"]["cleanup"]
    value["session"]["cleanup"] = {
        "status": cleanup.get("status"),
        "errors": [
            e
            for e in cleanup.get("errors", [])
            if isinstance(e, str) and re.fullmatch(r"[A-Z_]{1,64}", e)
        ],
    }
    value["session"]["transport"] = {
        k: v
        for k, v in value["session"]["transport"].items()
        if k in {"sent", "received", "dedup_entries"} and type(v) is int
    }
    if recovery is not None:
        value["cleanup_recovery"] = [
            {
                "status": r.get("status"),
                "errors": [
                    e
                    for e in r.get("errors", [])
                    if isinstance(e, str) and re.fullmatch(r"[A-Z_]{1,64}", e)
                ],
            }
            for r in recovery
        ]
    raw = json.dumps(value, ensure_ascii=False, indent=2)
    if any(secret and secret in raw for secret in secrets):
        raise ValueError("EXPORT_PRIVACY_FAILED")

    def check(item):
        if isinstance(item, str) and (
            re.search(r"[A-Za-z]:[\\/]", item) or item.startswith(("/", "\\\\"))
        ):
            raise ValueError("EXPORT_PRIVACY_FAILED")
        if isinstance(item, dict):
            for v in item.values():
                check(v)
        elif isinstance(item, list):
            for v in item:
                check(v)

    check(value)
    target = Path(path)
    temporary = target.with_suffix(target.suffix + ".tmp")
    temporary.write_text(raw, encoding="utf-8")
    os.replace(temporary, target)


class CancelRunner(ProcessRunner):
    def __init__(self, event):
        self.event = event

    def run(self, argv, **kwargs):
        return super().run(argv, cancel_event=self.event, **kwargs)


class Bench:
    def __init__(self):
        self.settings = load_settings()
        self.events = queue.Queue()
        self.pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="bench")
        self.cancel = threading.Event()
        self.busy = False
        self.generation = 0
        self.devices = []
        self.selected = None
        self.scan = None
        self.report = None
        self.report_scan = None
        self.report_serial = None
        self.last_cleanup = None
        self.session = None
        self.snapshot = None
        self.closed = False

    def job(self, name, fn):
        if self.busy or self.closed:
            return False
        self.busy = True
        self.cancel = threading.Event()
        generation = self.generation

        def work():
            try:
                self.events.put((generation, name, fn(), None))
            except Exception as error:
                code = getattr(error, "code", str(error))
                if not re.fullmatch(r"[A-Z_]{1,64}", code):
                    code = "OPERATION_FAILED"
                self.events.put((generation, name, None, code))

        self.pool.submit(work)
        return True

    def client(self):
        return AdbClient(find_adb(self.settings["adb"] or None), runner=CancelRunner(self.cancel))

    def refresh(self):
        def action():
            c = self.client()
            return c.version(), c.devices()

        return self.job("devices", action)

    def select(self, index):
        if self.busy or self.session:
            return False
        self.generation += 1
        selected = self.devices[index] if 0 <= index < len(self.devices) else None
        same = self.selected and selected and self.selected.serial == selected.serial
        if not same:
            self.scan = None
            self.report = None
            self.report_scan = None
            self.report_serial = None
        elif self.selected.transport_id != selected.transport_id:
            self.scan = None
        self.selected = selected
        return True

    def read(self):
        target = self.selected
        if not target:
            return False

        def action():
            c = self.client()
            c.assert_same(target, 5)
            value = scan_device(c, target.serial).model_dump()
            c.assert_same(target, 5)
            return value

        return self.job("scan", action)

    def artifact(self):
        tools = Tools.find()
        runner = CancelRunner(self.cancel)
        identity = DevelopmentIdentity(tools.java, runner, core=True)
        return Artifact(
            Path(self.settings["apk"]),
            tools,
            runner,
            policy=identity.policy,
            bootstrap_signer=identity,
        )

    def inspect(self):
        target = self.selected

        def action():
            artifact = self.artifact()
            c = self.client()
            c.assert_same(target, 5)
            return PackageOps(c, target, artifact).inspect()

        return self.job("apk", action)

    def start(self, modes):
        if not self.selected or self.session or self.busy:
            return False
        target = self.selected
        self.report = None
        self.report_scan = copy.deepcopy(self.scan)
        self.last_cleanup = None
        self.report_serial = target.serial
        session = DiagnosticSession(
            Path(self.settings["apk"]),
            serial=target.serial,
            tests=tuple(modes),
            adb_path=self.settings["adb"] or None,
            owner_consent=True,
            expected_transport_id=target.transport_id,
        )
        for code, mode in modes.items():
            session.controller.start_test(code, mode)
        self.session = session
        self.snapshot = session.controller.snapshot
        try:
            session.start()
        except Exception:
            self.session = None
            raise
        return True

    def command(self, name, *args):
        if self.session:
            try:
                getattr(self.session.controller, name)(*args)
            except Exception:
                self.events.put((self.generation, "command", None, "CONFLICTING_ACTION"))

    def stop(self):
        self.cancel.set()
        if self.session:
            self.session.stop()

    def poll(self):
        result = []
        while not self.events.empty():
            generation, name, data, error = self.events.get_nowait()
            if name != "command":
                self.busy = False
            if generation != self.generation:
                continue
            if not error:
                if name == "devices":
                    self.devices = data[1]
                if name == "scan":
                    self.scan = data
                if name == "cleanup":
                    self.last_cleanup = data
            result.append((name, data, error))
        for name, data, _error in result:
            if name == "report" and data:
                self.report = data
                self.session = None
        if self.session:
            self.snapshot = self.session.controller.snapshot
            if self.snapshot.state == "CLOSED" and not self.busy:
                session = self.session
                self.job("report", lambda: session.wait(0.1))
        return result

    def recover(self):
        target = self.selected

        def action():
            c = self.client()
            c.assert_same(target, 5)
            a = self.artifact()
            rows = []
            for path in receipt_directory().glob("*.json"):
                # Only this selected phone; strict verifier handles identity/certificate/lock.
                if path.stat().st_size > 8192:
                    raise ValueError("CLEANUP_RECEIPT_INVALID")
                data = json.loads(path.read_text("utf-8"))
                if data.get("serial") == target.serial:
                    rows.append(cleanup_receipt(c, a, path, target.serial))
            return rows

        return self.job("cleanup", action)

    def export(self, path):
        if not self.report:
            return False
        return self.job(
            "export",
            lambda: export_report(
                path,
                self.report_scan,
                self.report,
                [self.report_serial] if self.report_serial else [],
                self.last_cleanup,
            ),
        )

    def shutdown(self):
        self.stop()
        self.closed = True
        self.pool.shutdown(wait=False, cancel_futures=True)
