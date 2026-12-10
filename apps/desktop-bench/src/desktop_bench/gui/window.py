"""Bench view: reusable cards and registry-driven rows, no ADB/socket calls."""

import json

from inspection_contracts.core_bridge import DESCRIPTORS
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QScrollArea,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from .design import STYLE, button, card, label, row

NAMES = {"battery.basic": "Батарея", "memory.basic": "Оперативная память"}
MODES = {
    "automatic": "Автоматически",
    "manual": "Ввод на телефоне",
    "interactive": "По нажатию на телефоне",
}
STATUS = {
    "MEASURED": "Измерено",
    "PASS": "Исправно по критерию",
    "FAIL": "Обнаружен дефект",
    "ERROR": "Ошибка",
    "SKIPPED": "Пропущено",
    "UNSUPPORTED": "Не поддерживается",
    "UNKNOWN": "Неизвестно",
    "CANCELLED": "Отменено",
    "INTERRUPTED": "Прервано",
    "QUEUED": "В очереди",
    "RUNNING": "Выполняется",
    "AWAITING_USER": "Действие на телефоне",
    "AWAITING_PERMISSION": "Разрешение на телефоне",
    "PAUSED": "Приостановлено",
    "CANCELLING": "Останавливается",
    "FINISHED": "Завершено",
    "PREFLIGHT": "Подготовка",
    "INSTALLING": "Установка приложения",
    "AUTHENTICATING": "Защищённое подключение",
    "AWAITING_CONSENT": "Ожидается согласие на телефоне",
    "READY": "Можно повторить тест или завершить",
    "COMPLETING": "Завершение",
    "CLEANUP": "Очистка ресурсов",
    "CLOSED": "Сессия закрыта",
    "COMPLETE": "Завершено",
    "PARTIAL": "Частичный результат",
    "PENDING": "Ожидает очистки",
}
ERRORS = {
    "DEVICE_NOT_FOUND": "Телефон отключён. Подключите тот же аппарат и обновите список.",
    "CLEANUP_RECEIPT_INVALID": "Запись очистки повреждена. Нужна проверка разработчиком.",
    "NO_DEVICES": "Телефон не найден. Подключите data-кабель и разрешите USB-отладку.",
    "ADB_NOT_FOUND": "ADB не найден. Укажите platform-tools/adb.exe в настройках.",
    "SDK_TOOLS_NOT_FOUND": (
        "Для проверки подписи APK нужен локальный набор инструментов. О"
        "ткройте помощь по подготовке runtime. SDK/JDK для открытия GUI"
        " и ADB-сканирования не требуются."
    ),
    "DEVELOPMENT_IDENTITY_NOT_INITIALIZED": (
        "Не настроен разработческий ключ release. Подготовьте его по RE"
        "ADME; чужой ключ автоматически не принимается."
    ),
    "DEVICE_UNAUTHORIZED": (
        "Разблокируйте телефон и подтвердите запрос «Разрешить отладку по USB?»."
    ),
    "DEVICE_OFFLINE": "Телефон offline. Переподключите кабель и обновите список.",
    "DEVICE_CHANGED": "Подключение изменилось. Обновите список и выберите телефон заново.",
    "OPERATION_CANCELLED": "Операция отменена.",
    "APK_SIGNATURE_MISMATCH": (
        "Подпись APK не совпадает с доверенным сертификатом. Выберите наш core APK."
    ),
    "APK_NOT_FOUND_OR_TOO_LARGE": (
        "Совместимый core APK не найден. Выберите собранный APK в настройках."
    ),
    "INSTALL_FAILED_USER_RESTRICTED": (
        "Телефон отклонил установку. Подтвердите штатный запрос на теле"
        "фоне; защиту отключать не нужно."
    ),
    "CONFLICTING_ACTION": "Это действие уже завершено или сейчас недоступно. Состояние обновлено.",
    "EXPORT_PRIVACY_FAILED": (
        "Экспорт остановлен: обнаружены приватные данные или путь. Исходные результаты не изменены."
    ),
}
FIELDS = {
    "manufacturer": "Производитель",
    "brand": "Бренд",
    "model": "Модель",
    "model_code": "Код модели",
    "android_version": "Android",
    "api_level": "API Level",
    "firmware_version": "Прошивка",
    "security_patch": "Патч безопасности",
    "processor": "Процессор",
    "cpu_platform": "Платформа",
    "architectures": "Архитектура",
    "ram_total_bytes": "RAM (данные ОС)",
    "data_total_bytes": "Раздел данных",
    "data_available_bytes": "Доступно на разделе",
    "screen_physical": "Разрешение экрана",
    "screen_override": "Переопределение экрана",
    "battery_charge_percent": "Заряд",
    "battery_temperature_c": "Температура батареи",
    "battery_voltage_mv": "Напряжение батареи",
}
METRICS = {
    "battery.charge": "Заряд",
    "battery.temperature": "Температура",
    "battery.voltage": "Напряжение",
    "battery.charging_state": "Зарядка",
    "battery.power_source": "Источник питания",
    "battery.present": "Батарея обнаружена",
    "battery.technology": "Технология",
    "memory.total": "Объём RAM (ОС)",
    "memory.available": "Доступно RAM",
    "memory.threshold": "Порог low memory",
    "memory.low": "Сигнал low memory",
}
VALUES = {
    "charging": "Заряжается",
    "discharging": "Разряжается",
    "full": "Полный заряд",
    "not_charging": "Не заряжается",
    "usb": "USB",
    "ac": "Сеть (по данным Android)",
    "wireless": "Беспроводная зарядка",
    "none": "Нет",
}


REASONS = {
    "not_available": "Android не предоставил параметр",
    "permission_denied": "нет системного разрешения",
    "not_run": "измерение не выполнялось",
    "not_reported": "значение не передано",
    "operator_not_reported": "оператор не сообщил значение",
    "timeout": "истекло время ожидания",
    "scan_timeout": "истекло время сканирования",
    "disconnected": "телефон отключён",
    "transport_changed": "USB-подключение изменилось",
    "invalid_data": "система вернула некорректные данные",
    "command_failed": "ошибка чтения",
    "untrusted_source": "источник не подтверждён",
    "output_limit": "превышен допустимый объём ответа",
}


def display(value, unit=None, reason=None):
    if value is None:
        return "Нет данных" + (" — " + REASONS.get(reason, "причина: " + reason) if reason else "")
    if isinstance(value, bool):
        return "Да" if value else "Нет"
    if isinstance(value, dict):
        return f"{value.get('width', '—')} × {value.get('height', '—')}"
    if isinstance(value, list):
        return ", ".join(str(v) for v in value)
    if unit == "bytes":
        return f"{value / 1024**3:.2f} ГиБ"
    suffix = {"percent": " %", "celsius": " °C", "millivolts": " мВ"}.get(unit, "")
    if isinstance(value, (int, float)):
        return f"{value:g}{suffix}"
    return VALUES.get(str(value), str(value))


def table(headers):
    w = QTableWidget(0, len(headers))
    w.setHorizontalHeaderLabels(headers)
    w.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
    w.verticalHeader().hide()
    w.setShowGrid(False)
    w.setAlternatingRowColors(False)
    w.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
    w.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
    w.verticalHeader().setDefaultSectionSize(42)
    return w


def fill(widget, rows):
    widget.setRowCount(len(rows))
    for r, values in enumerate(rows):
        for c, value in enumerate(values):
            widget.setItem(r, c, QTableWidgetItem(str(value)))


class Window(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Inspection Bench — диагностика Android")
        self.resize(1366, 820)
        self.setMinimumSize(800, 420)
        self.setStyleSheet(STYLE)
        self.presenter = None
        self.closing = False
        self.last_attempts = None
        root = QWidget()
        root.setObjectName("canvas")
        self.setCentralWidget(root)
        shell = QHBoxLayout(root)
        shell.setContentsMargins(0, 0, 0, 0)
        shell.setSpacing(0)
        self.sidebar = QWidget()
        self.sidebar.setObjectName("sidebar")
        self.sidebar.setFixedWidth(218)
        nav = QVBoxLayout(self.sidebar)
        self.nav_layout = nav
        nav.setContentsMargins(20, 30, 20, 22)
        nav.setSpacing(10)
        nav.addWidget(label("INSPECTION", "eyebrow"))
        nav.addWidget(label("Bench", "title"))
        nav.addSpacing(24)
        self.nav = []
        for i, (text, symbol) in enumerate(
            [
                ("Проверка", "grid"),
                ("Текущая сессия", "phone"),
                ("Настройки", "settings"),
                ("Помощь", "help"),
            ]
        ):
            b = button(text, "nav", symbol)
            b.setCheckable(True)
            b.setAccessibleName(text)
            b.clicked.connect(lambda _, n=i: self.navigate(n))
            nav.addWidget(b)
            self.nav.append(b)
        nav.addSpacing(18)
        for text in ["Каталог · позже", "История · позже", "Заявки · позже"]:
            b = button(text, "nav")
            b.setEnabled(False)
            nav.addWidget(b)
        nav.addStretch()
        nav.addWidget(label("Локальный стенд R2", "muted"))
        nav.addWidget(label("Центральная система\nещё не подключена", "muted"))
        shell.addWidget(self.sidebar)
        content = QWidget()
        main = QVBoxLayout(content)
        main.setContentsMargins(28, 26, 28, 20)
        main.setSpacing(18)
        self.title = label("Новая диагностика", "title")
        self.adb_status = label("ADB · проверяется", "muted")
        top = row(self.title, self.adb_status)
        top.setStretch(0, 1)
        main.addLayout(top)
        self.notice = label(
            ("Подключите Android-телефон по USB. Все показания поступают с выбранного устройства."),
            "notice",
        )
        main.addWidget(self.notice)
        self.pages = QStackedWidget()
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(self.pages)
        main.addWidget(scroll, 1)
        shell.addWidget(content, 1)
        self.connection_page()
        self.session_page()
        self.settings_page()
        self.help_page()
        self.progress = QProgressBar()
        self.progress.setRange(0, 1)
        self.progress.setValue(0)
        main.addWidget(self.progress)
        self.footer = label("Готово к подключению", "muted")
        self.stop = button("Остановить", "danger")
        self.finish = button("Завершить и очистить", "primary", "check")
        self.stop.clicked.connect(lambda: self.presenter.stop())
        self.finish.clicked.connect(lambda: self.presenter.command("finish"))
        bottom = row(self.footer, self.stop, self.finish)
        bottom.addWidget(self.export)
        bottom.setStretch(0, 1)
        main.addLayout(bottom)
        self.navigate(0)

    def connection_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(16)
        frame, box = card(
            "01   Подключение",
            "Разблокируйте телефон, включите USB-отладку и подтвердите доверие к этому ПК.",
        )
        self.devices = QComboBox()
        self.devices.setAccessibleName("Выбор Android-устройства")
        self.devices.setMinimumWidth(200)
        self.devices.addItem("Устройство не выбрано")
        self.refresh = button("Обновить", symbol="refresh")
        self.refresh.clicked.connect(lambda: self.presenter.refresh())
        self.devices.currentIndexChanged.connect(
            lambda index: self.presenter.select(index - 1) if self.presenter else None
        )
        box.addLayout(row(self.devices, self.refresh))
        layout.addWidget(frame)
        self.device_card, box = card("Паспорт устройства", "Характеристики выбранного телефона")
        self.device_name = label("Ожидаем устройство", "heading")
        box.addWidget(self.device_name)
        self.device_note = label("При запросе RSA нажмите «Разрешить» на телефоне.", "muted")
        box.addWidget(self.device_note)
        self.scan_button = button("Получить характеристики", "primary", "phone")
        self.scan_button.clicked.connect(lambda: self.presenter.scan())
        self.recover = button("Завершить оставшуюся очистку")
        self.recover.clicked.connect(lambda: self.presenter.recover())
        box.addLayout(row(self.scan_button, self.recover))
        self.properties = table(["Характеристика", "Значение"])
        box.addWidget(self.properties, 1)
        layout.addWidget(self.device_card, 1)
        self.prepare = button("К диагностике", "primary", "arrow")
        self.prepare.clicked.connect(lambda: self.navigate(1))
        layout.addWidget(self.prepare, alignment=Qt.AlignmentFlag.AlignRight)
        self.pages.addWidget(page)

    def session_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(16)
        self.steps = label("ПОДКЛЮЧЕНИЕ   →   ПОДГОТОВКА   →   ТЕСТЫ   →   ИТОГ", "eyebrow")
        layout.addWidget(self.steps)
        frame, box = card(
            "Проверки устройства",
            ("Параметры батареи и доступная RAM — наблюдения, а не заключение об исправности."),
        )
        self.modes = {}
        self.retry_buttons = {}
        for d in DESCRIPTORS:
            mode = QComboBox()
            mode.setAccessibleName("Режим проверки: " + NAMES.get(d.code, d.code))
            for m in d.modes:
                mode.addItem(MODES.get(m, m), m)
            self.modes[d.code] = mode
            retry = button("Повторить")
            retry.clicked.connect(
                lambda _, code=d.code: self.presenter.command(
                    "retry_test", code, self.modes[code].currentData()
                )
            )
            self.retry_buttons[d.code] = retry
            box.addLayout(row(label(NAMES.get(d.code, d.code), "heading"), mode, retry))
        self.check_apk = button("Проверить APK")
        self.check_apk.clicked.connect(lambda: self.presenter.inspect())
        self.consent = QCheckBox(
            "Владелец разрешил установку, диагностику и удаление нашего приложения"
        )
        self.start = button("Начать диагностику", "primary", "arrow")
        self.start.clicked.connect(lambda: self.presenter.start())
        box.addWidget(self.consent)
        box.addLayout(row(self.check_apk, self.start))
        layout.addWidget(frame)
        self.phone_action = label(
            "После запуска подтвердите согласие в приложении на телефоне.", "notice"
        )
        layout.addWidget(self.phone_action)
        self.tabs = QTabWidget()
        self.measurements = table(["Измерение", "Значение", "Результат"])
        self.attempts = table(["Проверка", "Попытка", "Режим", "Результат"])
        self.tabs.addTab(self.measurements, "Результаты")
        self.tabs.addTab(self.attempts, "История попыток")
        self.tabs.setMinimumHeight(260)
        layout.addWidget(self.tabs, 1)
        self.cancel_test = button("Отменить текущий тест")
        self.cancel_test.clicked.connect(lambda: self.presenter.cancel_test())
        self.export = button("Экспорт JSON")
        self.export.clicked.connect(lambda: self.presenter.export())
        self.details = button("Технические сведения")
        self.details.clicked.connect(self.show_details)
        layout.addLayout(row(self.cancel_test, self.details, self.export))
        layout.addWidget(
            label(
                ("Оценка стоимости и грейд недоступны — соответствующие модули ещё не подключены."),
                "muted",
            )
        )
        self.pages.addWidget(page)

    def settings_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        frame, box = card(
            "Настройки рабочего места",
            "Настройки сохраняются локально. Изменения применяются к следующей сессии.",
        )
        self.apk_path = QLineEdit()
        self.apk_path.setAccessibleName("Путь к core APK")
        self.apk_path.setPlaceholderText("Автоматический поиск собранного core APK")
        self.adb_path = QLineEdit()
        self.adb_path.setAccessibleName("Путь к ADB")
        self.adb_path.setPlaceholderText("Автоматически: SDK, окружение, PATH")
        apk_pick = button("Выбрать APK")
        apk_pick.clicked.connect(lambda: self.pick_file(self.apk_path, "Android APK (*.apk)"))
        adb_pick = button("Выбрать ADB")
        adb_pick.clicked.connect(lambda: self.pick_file(self.adb_path, "ADB (adb.exe)"))
        box.addWidget(label("Диагностическое приложение core release"))
        box.addLayout(row(self.apk_path, apk_pick))
        box.addWidget(label("ADB · необязательно"))
        box.addLayout(row(self.adb_path, adb_pick))
        self.save = button("Сохранить настройки", "primary")
        self.save.clicked.connect(lambda: self.presenter.save())
        box.addWidget(self.save, alignment=Qt.AlignmentFlag.AlignLeft)
        layout.addWidget(frame)
        layout.addStretch()
        self.pages.addWidget(page)

    def help_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        frame, box = card("Подключение без лишних шагов")
        for title, text in [
            (
                "1. Подключите телефон",
                (
                    "Используйте data-кабель, разблокируйте телефон, включите USB-о"
                    "тладку. Подтвердите RSA-запрос. Защитные настройки не отключай"
                    "те."
                ),
            ),
            (
                "2. Выберите устройство",
                (
                    "Обновите список. Unauthorized — ожидается разрешение на телефо"
                    "не. Offline — переподключите кабель. При нескольких телефонах "
                    "выберите нужный."
                ),
            ),
            (
                "3. Разрешите диагностику",
                (
                    "Подтвердите установку, затем отдельное согласие внутри Inspect"
                    "ion. Ручные и интерактивные действия выполняются на телефоне."
                ),
            ),
            (
                "4. Завершите и очистите",
                (
                    "Нажмите «Завершить и очистить». После USB loss подключите тот "
                    "же аппарат и используйте «Завершить оставшуюся очистку». Продо"
                    "лжения старой сессии нет."
                ),
            ),
            (
                "Инструменты release",
                (
                    "Окно и чтение ADB работают без JDK/SDK. Проверка подписи и boo"
                    "tstrap используют подготовленный локальный runtime. Подготовка"
                    " разработчиком: scripts/prepare-gui-runtime.ps1; ключ остаётся"
                    " вне репозитория."
                ),
            ),
        ]:
            box.addWidget(label(title, "heading"))
            box.addWidget(label(text, "muted"))
        layout.addWidget(frame)
        layout.addStretch()
        self.pages.addWidget(page)

    def navigate(self, index):
        self.pages.setCurrentIndex(index)
        self.title.setText(
            ["Новая диагностика", "Диагностика устройства", "Настройки", "Помощь с подключением"][
                index
            ]
        )
        for i, b in enumerate(self.nav):
            b.setChecked(i == index)

    def pick_file(self, field, pattern):
        path, _ = QFileDialog.getOpenFileName(self, "Выберите файл", "", pattern)
        if path:
            field.setText(path)

    def show_details(self):
        b = self.presenter.bench
        lines = ["Протокол USB: 1.2.0", "Показания не подтверждают полную исправность устройства."]
        if b.report:
            lines += [
                "Сессия: " + STATUS.get(b.report["status"], b.report["status"]),
                "Очистка: " + STATUS.get(b.report["cleanup"]["status"], "Неизвестно"),
            ]
        attempts = (
            json.loads(b.snapshot.attempts_json)
            if b.session and b.snapshot
            else (b.report or {}).get("attempts", [])
        )
        for a in attempts:
            result = a.get("result") or {}
            lines.append(
                f"{a['test_code']} · попытка {a['attempt']} · {a.get('observed_reason') or '—'}"
            )
            if result:
                lines.append(
                    f"Версия теста: {result['test_version']}; источник: {result['source']} "
                    f"{result['source_version']}; способ: {result['method']}"
                )
                lines += [
                    f"{m['code']}: {m['evidence'] or m['reason_code']}" for m in result["metrics"]
                ]
        QMessageBox.information(self, "Технические сведения", "\n".join(lines))

    def show_error(self, code):
        self.notice.setProperty("role", "error")
        self.notice.setText(
            ERRORS.get(
                code, "Операция не завершена. Проверьте подключение и повторите. Код: " + code
            )
        )
        self.notice.style().unpolish(self.notice)
        self.notice.style().polish(self.notice)

    def message(self, text):
        self.notice.setProperty("role", "notice")
        self.notice.setText(text)
        self.notice.style().unpolish(self.notice)
        self.notice.style().polish(self.notice)

    def render(self, bench):
        active = bench.session is not None
        ready = bench.selected is not None and any(
            d.serial == bench.selected.serial
            and d.transport_id == bench.selected.transport_id
            and d.state == "device"
            for d in bench.devices
        )
        busy = bench.busy or active
        for w in [
            self.devices,
            self.refresh,
            self.scan_button,
            self.recover,
            self.check_apk,
            self.save,
            self.apk_path,
            self.adb_path,
        ]:
            w.setEnabled(not busy)
        self.scan_button.setEnabled(ready and not busy)
        self.recover.setEnabled(ready and not busy)
        self.prepare.setEnabled(ready)
        self.check_apk.setEnabled(ready and not busy)
        self.start.setEnabled(ready and not busy and self.consent.isChecked())
        self.stop.setEnabled(busy)
        self.finish.setEnabled(
            active and bench.snapshot is not None and bench.snapshot.state == "READY"
        )
        self.export.setEnabled(bench.report is not None and not busy)
        for mode in self.modes.values():
            mode.setEnabled(not busy)
        s = bench.snapshot
        attempts = (
            json.loads(s.attempts_json)
            if active and s
            else (bench.report or {}).get("attempts", [])
        )
        for code, b in self.retry_buttons.items():
            b.setEnabled(
                active
                and s is not None
                and s.state in {"READY", "RUNNING"}
                and any(a["test_code"] == code and a["state"] == "FINISHED" for a in attempts)
                and not any(a["test_code"] == code and a["state"] != "FINISHED" for a in attempts)
            )
        self.cancel_test.setEnabled(
            active and any(a["state"] not in {"QUEUED", "FINISHED", "CANCELLING"} for a in attempts)
        )
        self.progress.setRange(0, 0 if busy else 1)
        self.progress.setValue(0 if busy else 1)
        if active and s:
            events = json.loads(s.events_json)
            active_run = next(
                (a["run_id"] for a in attempts if a["state"] not in {"FINISHED", "QUEUED"}), None
            )
            progress = next(
                (
                    e["payload"].get("progress")
                    for e in reversed(events)
                    if e["type"] == "TEST_EVENT"
                    and e["payload"].get("event") == "PROGRESS"
                    and e["payload"].get("run_id") == active_run
                ),
                None,
            )
            if progress is not None:
                self.progress.setRange(0, 100)
                self.progress.setValue(progress)
            self.footer.setText(
                f"{STATUS.get(s.state, s.state)} · осталось "
                f"{int(s.remaining_s) // 60}:{int(s.remaining_s) % 60:02d}"
                f" · событий: {len(events)}"
            )
            p = json.loads(s.prompt_json) if s.prompt_json else None
            if p:
                self.phone_action.setText(
                    "На телефоне: "
                    + (
                        {
                            "charge_percent": "введите наблюдаемый процент заряда и подтвердите.",
                            "confirm_memory": "нажмите «Начать чтение памяти».",
                        }.get(p["label_code"], "выполните действие, указанное в приложении.")
                    )
                    + " Можно отменить тест или остановить диагностику."
                )
            elif s.state == "AWAITING_CONSENT":
                self.phone_action.setText(
                    "На телефоне нажмите «Разрешить диагностику». До согласия измерений нет."
                )
            else:
                self.phone_action.setText(STATUS.get(s.state, s.state))
        elif bench.report:
            if self.pages.currentIndex() == 1:
                self.title.setText("Результаты диагностики")
                self.steps.setText(
                    "ИТОГ · измерения и история попыток · оценка стоимости недоступна"
                )
            self.footer.setText(
                "Сессия: "
                + STATUS.get(bench.report["status"], "Неизвестно")
                + " · очистка: "
                + STATUS.get(bench.report["cleanup"]["status"], "Неизвестно")
            )
            self.phone_action.setText(
                "Диагностика завершена. Результаты доступны для экспорта. Для н"
                "овой проверки начните новую сессию."
            )
            if bench.last_cleanup and all(r["status"] == "COMPLETE" for r in bench.last_cleanup):
                self.footer.setText("Очистка после восстановления завершена. Отчёт сохранён.")
        elif bench.busy:
            self.footer.setText("Выполняется операция. Окно остаётся доступным.")
        else:
            self.footer.setText("Готово к работе")
        key = json.dumps(attempts, sort_keys=True)
        if key != self.last_attempts:
            self.last_attempts = key
            fill(
                self.attempts,
                [
                    (
                        NAMES.get(a["test_code"], a["test_code"]),
                        a["attempt"],
                        MODES.get(a["mode"], a["mode"]),
                        STATUS.get(a.get("observed_status") or a["state"], a["state"]),
                    )
                    for a in attempts
                ],
            )
            rows = []
            latest = {a["test_code"]: a for a in attempts if a.get("result")}
            for a in latest.values():
                for m in (a.get("result") or {}).get("metrics", []):
                    rows.append(
                        (
                            METRICS.get(m["code"], m["code"]) + f" · #{a['attempt']}",
                            display(m["value"], m["unit"], m["reason_code"]),
                            STATUS.get(m["status"], m["status"]),
                        )
                    )
            fill(self.measurements, rows)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        narrow = self.width() < 1100
        self.sidebar.setFixedWidth(76 if narrow else 218)
        self.nav_layout.setContentsMargins(12 if narrow else 20, 28, 12 if narrow else 20, 22)
        for item in self.sidebar.findChildren(type(self.title)):
            item.setVisible(not narrow)
        for item in self.sidebar.findChildren(type(self.start)):
            if item not in self.nav:
                item.setVisible(not narrow)
        for i, b in enumerate(self.nav):
            b.setText("" if narrow else ["Проверка", "Текущая сессия", "Настройки", "Помощь"][i])
            b.setToolTip(["Проверка", "Текущая сессия", "Настройки", "Помощь"][i])

    def closeEvent(self, event):
        b = self.presenter.bench if self.presenter else None
        if b and (b.session or b.busy):
            event.ignore()
            if self.closing:
                return
            if (
                QMessageBox.question(
                    self,
                    "Завершить диагностику?",
                    "Остановить работу, выполнить безопасную очистку и закрыть окно?",
                )
                != QMessageBox.StandardButton.Yes
            ):
                return
            self.closing = True
            self.presenter.stop()
            self.message(
                "Останавливаем работу и освобождаем ресурсы. Если телефон отклю"
                "чён, очистка останется ожидающей."
            )
            return
        if b:
            b.shutdown()
        event.accept()
