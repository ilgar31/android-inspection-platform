"""Pure parsers for allowlisted technical outputs, with explicit units and nulls."""

import re
from datetime import date

MAX_BYTES = 9_007_199_254_740_991


def text_value(raw: str) -> str | None:
    value = raw.strip()
    if not value or value.lower() in {"unknown", "null", "none", "n/a"}:
        return None
    if len(value) > 256 or any(ord(char) < 32 or ord(char) == 127 for char in value):
        return None
    return value


def integer(raw: str, minimum: int, maximum: int) -> int | None:
    value = raw.strip()
    if not re.fullmatch(r"-?[0-9]{1,16}", value):
        return None
    number = int(value)
    return number if minimum <= number <= maximum else None


def property_value(name: str, raw: str):
    value = text_value(raw)
    if value is None:
        return None
    if name == "api_level":
        return integer(value, 1, 999)
    if name == "security_patch":
        try:
            return (
                value
                if re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value) and date.fromisoformat(value)
                else None
            )
        except ValueError:
            return None
    if name == "architectures":
        abis = value.split(",")
        if len(abis) <= 16 and all(re.fullmatch(r"[a-zA-Z0-9_-]{1,32}", abi) for abi in abis):
            return abis
        return None
    return value


def mem_total(raw: str) -> int | None:
    matches = re.findall(r"^MemTotal:\s*([0-9]+)\s+kB\s*$", raw, re.MULTILINE)
    if len(matches) != 1:
        return None
    kib = integer(matches[0], 1, MAX_BYTES // 1024)
    return kib * 1024 if kib is not None else None


def storage(raw: str) -> tuple[int | None, int | None]:
    lines = raw.splitlines()
    if not lines or not re.search(r"\b(?:1K-blocks|1024-blocks)\b", lines[0]):
        return None, None
    # The fixed query `df -k /data` may report its user bind mount on Android.
    rows = [
        line.split()
        for line in lines[1:]
        if line.split() and re.fullmatch(r"/data(?:/user/[0-9]+)?", line.split()[-1])
    ]
    if len(rows) != 1 or len(rows[0]) != 6:
        return None, None
    _, total_text, used_text, available_text, percent, _ = rows[0]
    total = integer(total_text, 1, MAX_BYTES // 1024)
    used = integer(used_text, 0, MAX_BYTES // 1024)
    available = integer(available_text, 0, MAX_BYTES // 1024)
    if (
        None in (total, used, available)
        or available > total
        or used > total
        or not re.fullmatch(r"[0-9]{1,3}%", percent)
    ):
        return None, None
    return total * 1024, available * 1024


def screen(raw: str) -> tuple[dict | None, dict | None]:
    def size(label):
        matches = re.findall(rf"^{label} size:\s*([0-9]+)x([0-9]+)\s*$", raw, re.MULTILINE)
        if len(matches) != 1:
            return None
        width, height = (integer(item, 1, 32768) for item in matches[0])
        return (
            {"width": width, "height": height} if width is not None and height is not None else None
        )

    return size("Physical"), size("Override")


def battery(raw: str) -> tuple[dict[str, int | float | None], str | None]:
    empty = {
        "battery_charge_percent": None,
        "battery_temperature_c": None,
        "battery_voltage_mv": None,
    }
    # Do not silently use developer-overridden readings or reset the device to obtain real ones.
    if "updates stopped" in raw.lower():
        return empty, "untrusted_source"
    fields = {}
    for line in raw.splitlines():
        if ":" in line:
            key, value = (part.strip() for part in line.split(":", 1))
            if key in {"level", "scale", "temperature", "voltage", "present"}:
                if key in fields:
                    return empty, "invalid_data"
                fields[key] = value
    if fields.get("present", "true").lower() != "true":
        return empty, "not_available"
    level = integer(fields.get("level", ""), 0, 10000)
    scale = integer(fields.get("scale", ""), 1, 10000)
    temperature = integer(fields.get("temperature", ""), -500, 1500)
    voltage = integer(fields.get("voltage", ""), 1, 30000)
    return {
        "battery_charge_percent": (
            100.0 * level / scale
            if level is not None and scale is not None and level <= scale
            else None
        ),
        "battery_temperature_c": temperature / 10.0 if temperature is not None else None,
        "battery_voltage_mv": voltage,
    }, None
