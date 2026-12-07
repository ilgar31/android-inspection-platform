"""Synthetic ADB responses, available only to pytest (never to the shipped CLI)."""

from desktop_bench.adb.client import READ_COMMANDS
from desktop_bench.adb.process import Output

VERSION = "Android Debug Bridge version 1.0.41\nVersion 35.0.2-synthetic\n"
ONE = (
    "List of devices attached\n"
    "SYNTHETIC_1 device product:fixture model:Fixture_Phone device:fixture transport_id:1\n"
)
TWO = ONE + "SYNTHETIC_2 device product:other model:Other_Phone device:other transport_id:2\n"
RESPONSES = {
    "manufacturer": "Fixture OEM\n",
    "brand": "Fixture\n",
    "model": "Fixture Phone\n",
    "model_code": "fixture\n",
    "android_version": "14\n",
    "api_level": "34\n",
    "firmware_version": "TEST.BUILD\n",
    "security_patch": "2026-01-05\n",
    "processor": "Fixture SoC\n",
    "cpu_platform": "fixture-platform\n",
    "architectures": "arm64-v8a,armeabi-v7a\n",
    "ram": "MemTotal:        8388608 kB\nMemFree: 1 kB\n",
    "storage": (
        "Filesystem 1K-blocks Used Available Use% Mounted on\n"
        "/dev/block/test 67108864 16777216 50331648 25% /data\n"
    ),
    "screen": "Physical size: 1080x2400\nOverride size: 720x1600\n",
    "battery": (
        "Current Battery Service state:\n  present: true\n  level: 80\n"
        "  scale: 100\n  temperature: 315\n  voltage: 4200\n"
    ),
}


class FakeRunner:
    environment = "synthetic-test-only"

    def __init__(self):
        self.calls = []
        self.listing = ONE
        self.responses = RESPONSES.copy()
        self.on_read = None
        self.read_count = 0

    def run(self, argv, *, timeout=5, max_output=65536):
        self.calls.append((argv, timeout))
        assert argv[1:4] == ["-H", "127.0.0.1", "-P"]
        command = tuple(argv[5:])
        if command == ("version",):
            return Output(VERSION, "", 0)
        if command == ("devices", "-l"):
            return Output(self.listing, "", 0)
        assert command[:1] == ("-t",)
        assert command[1] in {"1", "2"}
        name = next(name for name, value in READ_COMMANDS.items() if value == command[2:])
        self.read_count += 1
        if self.on_read:
            self.on_read(self, name)
        value = self.responses[name]
        if isinstance(value, Exception):
            raise value
        return value if isinstance(value, Output) else Output(value, "", 0)

    def check_server(self, port, protocol, timeout):
        assert protocol == 41 and timeout > 0
