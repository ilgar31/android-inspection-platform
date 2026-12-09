import hashlib
import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

SCRIPT = Path(__file__).resolve().parents[3] / "scripts/release-security-check.py"
spec = importlib.util.spec_from_file_location("release_experiment", SCRIPT)
experiment = importlib.util.module_from_spec(spec)
spec.loader.exec_module(experiment)


@pytest.fixture
def cleanup(tmp_path, monkeypatch):
    directory = tmp_path / "experiment"
    directory.mkdir()
    receipts = tmp_path / "normal"
    receipts.mkdir()
    monkeypatch.setattr(experiment, "experiment_directory", lambda: directory)
    monkeypatch.setattr(experiment, "receipt_directory", lambda: receipts)
    serial, session = "SYNTHETIC_1", "11111111-2222-4333-8444-555555555555"
    path = directory / (session + ".json")
    lock = receipts / (hashlib.sha256(serial.encode()).hexdigest() + ".lock")
    lock.write_text(session)
    artifacts = [
        SimpleNamespace(policy=SimpleNamespace(package=p), certificate=c)
        for p, c in [("own.release", "11" * 32), ("own.probe", "22" * 32)]
    ]
    data = {
        "session": session,
        "serial": serial,
        "model": "Fixture",
        "product": "fixture",
        "model_code": "fixture",
        "certificates": {a.policy.package: a.certificate for a in artifacts},
    }
    path.write_text(json.dumps(data))
    target = SimpleNamespace(model="Fixture", product="fixture", model_code="fixture")
    client = SimpleNamespace(select=lambda wanted: target)
    removed = []
    monkeypatch.setattr(
        experiment,
        "PackageOps",
        lambda c, t, a: SimpleNamespace(uninstall=lambda: removed.append(a.policy.package)),
    )
    return client, artifacts, path, lock, data, removed, target


def test_experiment_cleanup_removes_only_verified_pair_and_its_lock(cleanup):
    client, artifacts, path, lock, _, removed, _ = cleanup
    assert experiment.cleanup_experiment(client, artifacts, path)
    assert removed == ["own.probe", "own.release"]
    assert not path.exists() and not lock.exists()


@pytest.mark.parametrize("mutation", ["certificate", "serial", "lock", "model", "extra"])
def test_tampered_receipt_never_removes_anything(cleanup, mutation):
    client, artifacts, path, lock, data, removed, target = cleanup
    if mutation == "certificate":
        data["certificates"]["own.release"] = "ff" * 32
    elif mutation == "serial":
        data["serial"] = "OTHER_SYNTHETIC"
    elif mutation == "lock":
        lock.write_text("other-session")
    elif mutation == "model":
        target.model = "Other fixture"
    else:
        data["token"] = "synthetic-forbidden-field"
    path.write_text(json.dumps(data))
    assert not experiment.cleanup_experiment(client, artifacts, path, "SYNTHETIC_1")
    assert removed == [] and path.exists() and lock.exists()


def test_disconnect_keeps_cleanup_metadata_for_same_device(cleanup):
    client, artifacts, path, lock, _, removed, _ = cleanup

    def disconnected(wanted):
        raise OSError("synthetic disconnection")

    client.select = disconnected
    assert not experiment.cleanup_experiment(client, artifacts, path)
    assert path.exists() and lock.exists() and removed == []
