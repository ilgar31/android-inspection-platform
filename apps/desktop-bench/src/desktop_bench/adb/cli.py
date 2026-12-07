"""Operator commands for the R1 ADB harness."""

import argparse
import json

from inspection_contracts.device_snapshot import parse_device_snapshot
from pydantic import ValidationError

from .client import AdbClient, find_adb
from .process import AdbError
from .scan import scan_device
from .windows import pnp_hints

MESSAGES = {
    "ADB_SERVER_UNAVAILABLE": "Локальный порт не отвечает как ADB. Сервер не изменён.",
    "ADB_SERVER_VERSION_CONFLICT": "Конфликт версий ADB. Выберите совместимый adb.exe или порт.",
    "ADB_NOT_FOUND": "ADB не найден. Укажите --adb-path к platform-tools/adb.exe.",
    "ADB_EXEC_FAILED": "Не удалось запустить ADB. Проверьте путь и права доступа.",
    "ADB_INVALID_VERSION": "Не удалось подтвердить версию Android SDK Platform Tools.",
    "ADB_TIMEOUT": "ADB не ответил за отведённое время. Проверьте кабель и состояние телефона.",
    "ADB_OUTPUT_LIMIT": "Ответ ADB превышает допустимый размер.",
    "ADB_INVALID_OUTPUT": "Ответ ADB имеет неподдерживаемый формат.",
    "ADB_COMMAND_FAILED": "Ошибка команды ADB. Проверьте сервер, кабель и телефон.",
    "ADB_PERMISSION_DENIED": "Нет доступа. Разрешите штатную USB-отладку; защиту не обходить.",
    "NO_DEVICES": "Устройства ADB не найдены. Проверьте data-кабель, разблокировку и USB-отладку.",
    "MULTIPLE_DEVICES": "Несколько устройств. Выполните devices --show-serials и укажите --serial.",
    "DEVICE_NOT_FOUND": "Телефон отключён или не найден. Другой аппарат не выбран.",
    "DEVICE_UNAUTHORIZED": "Разблокируйте телефон и подтвердите RSA-запрос USB-отладки.",
    "DEVICE_OFFLINE": "Телефон offline. Переподключите кабель; ADB не перезапускается.",
    "DEVICE_UNSUPPORTED_STATE": "Состояние телефона не допускает сканирование.",
    "DEVICE_CHANGED": "Transport или признаки выбранного телефона изменились. Начните новый скан.",
    "USB_DEVICE_REQUIRED": "Нужен USB-телефон. Сетевые подключения и эмуляторы исключены.",
    "TRANSPORT_ID_UNAVAILABLE": "Нет transport_id. Без него безопасный скан не запускается.",
    "SNAPSHOT_VALIDATION_FAILED": "Данные не прошли проверку контракта; результат не опубликован.",
}
LABELS = {
    "manufacturer": "Производитель",
    "brand": "Бренд",
    "model": "Модель",
    "model_code": "Код устройства/модели",
    "android_version": "Android",
    "api_level": "API Level",
    "firmware_version": "Прошивка",
    "security_patch": "Патч безопасности",
    "processor": "Процессор (сообщённая SoC)",
    "cpu_platform": "Платформа CPU",
    "architectures": "Архитектуры ABI",
    "ram_total_bytes": "RAM, доступная системе",
    "data_total_bytes": "Раздел /data, всего",
    "data_available_bytes": "Раздел /data, доступно",
    "screen_physical": "Разрешение physical",
    "screen_override": "Разрешение override",
    "battery_charge_percent": "Заряд батареи",
    "battery_temperature_c": "Температура батареи",
    "battery_voltage_mv": "Напряжение батареи",
}


def safe_text(value) -> str:
    return "".join(char for char in str(value)[:256] if char.isprintable())


def device_view(device, show_serials=False) -> dict:
    return {
        "serial": device.serial if show_serials else "***" + device.serial[-4:],
        "state": device.state,
        "model": device.model,
        "product": device.product,
        "model_code": device.model_code,
        "transport_id": device.transport_id,
        "connection": "usb_candidate" if device.usb_candidate else "unsupported",
    }


def _positive_timeout(value):
    try:
        number = float(value)
    except ValueError:
        raise argparse.ArgumentTypeError("ожидается число секунд") from None
    if not 0 < number <= 300:
        raise argparse.ArgumentTypeError("таймаут должен быть больше 0 и не больше 300 секунд")
    return number


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="R1: read-only ADB, без установки APK")
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("doctor", "devices", "scan"):
        command = commands.add_parser(name)
        command.add_argument("--adb-path", help="явный путь к SDK adb.exe")
        command.add_argument("--server-port", type=int, default=5037)
        command.add_argument(
            "--timeout", type=_positive_timeout, default=5, help="таймаут команды, до 30 с"
        )
        command.add_argument(
            "--json", action="store_true", help="технический JSON, serial маскируется"
        )
        if name == "devices":
            command.add_argument(
                "--show-serials", action="store_true", help="показать serial локально для выбора"
            )
        if name == "scan":
            command.add_argument("--serial", help="точный serial из devices --show-serials")
            command.add_argument("--scan-timeout", type=_positive_timeout, default=60)
    args = parser.parse_args(argv)
    if not 1 <= args.server_port <= 65535 or args.timeout > 30:
        parser.error("server-port: 1..65535; timeout команды: 0 < timeout <= 30")
    try:
        client = AdbClient(
            find_adb(args.adb_path), server_port=args.server_port, timeout=args.timeout
        )
        version = client.version()
        if args.command == "scan":
            snapshot = scan_device(client, args.serial, scan_timeout=args.scan_timeout)
            encoded = snapshot.model_dump_json(indent=2)
            parse_device_snapshot(encoded.encode("utf-8"))
            if args.json:
                print(encoded)
            else:
                print(f"Скан: {snapshot.status}; источник ADB {snapshot.adb_version}")
                print("Это технические показания, не заключение об исправности.")
                for name in type(snapshot.fields).model_fields:
                    observed = getattr(snapshot.fields, name)
                    value = observed.value
                    if value is None:
                        rendered = f"null [{observed.status}: {observed.reason_code}]"
                    elif name.startswith("screen_"):
                        rendered = f"{value.width} × {value.height} pixels"
                    else:
                        rendered = safe_text(", ".join(value) if isinstance(value, list) else value)
                        if observed.unit:
                            rendered += " " + observed.unit
                    print(f"{LABELS[name]}: {rendered}")
                if snapshot.error_code:
                    print("Скан прерван: " + snapshot.error_code)
            return 3 if snapshot.status == "INTERRUPTED" else 0
        devices = client.devices()
        report = {
            "adb_path": str(client.executable),
            "adb_version": version,
            "server_host": "127.0.0.1",
            "server_port": client.server_port,
            "status": "DEVICES_FOUND" if devices else "NO_DEVICES",
            "devices": [
                device_view(device, getattr(args, "show_serials", False)) for device in devices
            ],
        }
        if args.command == "doctor" or not devices:
            report["pnp"] = pnp_hints()
        if args.json:
            print(json.dumps(report, ensure_ascii=False, indent=2))
        else:
            print(f"ADB {version}: {client.executable}; сервер 127.0.0.1:{client.server_port}")
            if not devices:
                print(MESSAGES["NO_DEVICES"])
                print(
                    "Пустой список ADB не доказывает отсутствие USB. PnP: "
                    + report["pnp"]["status"]
                )
            for device in devices:
                view = device_view(device, getattr(args, "show_serials", False))
                print(
                    safe_text(
                        f"{view['serial']}  {device.state}  {device.model or '?'}  "
                        f"transport={device.transport_id}"
                    )
                )
                if device.state in {"unauthorized", "offline"}:
                    print(MESSAGES["DEVICE_" + device.state.upper()])
            for device in report.get("pnp", {}).get("devices", []):
                print(
                    safe_text(
                        f"PnP: {device['name']} VID={device['vid']} PID={device['pid']} "
                        f"code={device['error_code']}"
                    )
                )
        return 0
    except KeyboardInterrupt:
        print('{"error_code":"CANCELLED"}' if args.json else "Скан отменён оператором.")
        return 130
    except AdbError as error:
        message = MESSAGES.get(error.code, "Операция ADB не выполнена.")
        print(
            json.dumps({"error_code": error.code, "message": message}, ensure_ascii=False)
            if args.json
            else f"{error.code}: {message}"
        )
        return 2
    except (ValidationError, ValueError):
        print(
            json.dumps({"error_code": "SNAPSHOT_VALIDATION_FAILED"})
            if args.json
            else MESSAGES["SNAPSHOT_VALIDATION_FAILED"]
        )
        return 2
