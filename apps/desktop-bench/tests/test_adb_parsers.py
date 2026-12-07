import pytest
from desktop_bench.adb import parsers


@pytest.mark.parametrize(
    "name,raw,expected",
    [
        ("manufacturer", " Fixture OEM\n", "Fixture OEM"),
        ("model", "unknown\n", None),
        ("model", "bad\x1b[0m", None),
        ("api_level", "0", None),
        ("api_level", "34.0", None),
        ("api_level", "34", 34),
        ("security_patch", "2024-02-29", "2024-02-29"),
        ("security_patch", "2026-02-29", None),
        ("architectures", "arm64-v8a,x86_64", ["arm64-v8a", "x86_64"]),
        ("architectures", "arm64-v8a,", None),
    ],
)
def test_properties(name, raw, expected):
    assert parsers.property_value(name, raw) == expected


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("MemTotal: 0 kB\n", None),
        ("MemTotal: 1024 kB\n", 1048576),
        ("MemTotal: 1024 kB\nMemTotal: 2048 kB\n", None),
        ("MemTotal: 1024 MB\n", None),
    ],
)
def test_ram_units(raw, expected):
    assert parsers.mem_total(raw) == expected


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("Physical size: 1080x2400\n", ({"width": 1080, "height": 2400}, None)),
        ("Physical size: 0x2400\n", (None, None)),
        ("Physical size: 1080x2400\nPhysical size: 720x1600\n", (None, None)),
    ],
)
def test_display_modes_are_not_guessed(raw, expected):
    assert parsers.screen(raw) == expected


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("level: 1\nscale: 2\ntemperature: -10\nvoltage: 4000", (50.0, -1.0, 4000)),
        ("level: 0\nscale: 100\ntemperature: 0\nvoltage: 0", (0.0, 0.0, None)),
        ("level: 101\nscale: 100\ntemperature: 9999\nvoltage: -1", (None, None, None)),
        ("level: 50\nscale: 100\npresent: false", (None, None, None)),
        ("level: 50\nlevel: 10\nscale: 100", (None, None, None)),
    ],
)
def test_battery_source_units_and_sentinels(raw, expected):
    parsed, _ = parsers.battery(raw)
    assert tuple(parsed.values()) == expected


def test_df_requires_known_units_and_exact_mountpoint():
    assert parsers.storage("Filesystem Size Used Avail Use% Mounted on\nx 1G 0 1G 0% /data") == (
        None,
        None,
    )
    assert parsers.storage(
        "Filesystem 1K-blocks Used Available Use% Mounted on\nx 1024 0 1024 0% /"
    ) == (None, None)


def test_android_df_reports_data_user_bind_mount():
    raw = (
        "Filesystem 1K-blocks Used Available Use% Mounted on\n"
        "/dev/block/test 1024 256 768 25% /data/user/0\n"
    )
    assert parsers.storage(raw) == (1048576, 786432)
