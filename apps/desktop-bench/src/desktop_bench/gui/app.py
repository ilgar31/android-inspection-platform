"""Qt adapter over Bench; widgets never own sockets or blocking processes."""

import sys

from PySide6.QtCore import QObject, QTimer
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox, QStyleFactory

from desktop_bench.application.bench import Bench, save_settings

from .window import STATUS, Window, display, fill


class Presenter(QObject):
    def __init__(self, view, bench=None):
        super().__init__(view)
        self.view = view
        self.bench = bench or Bench()
        view.presenter = self
        view.apk_path.setText(self.bench.settings["apk"])
        view.adb_path.setText(self.bench.settings["adb"])
        view.consent.toggled.connect(lambda _: view.render(self.bench))
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.poll)
        self.timer.start(100)
        self.refresh()

    def refresh(self):
        self.bench.refresh()
        self.view.render(self.bench)

    def select(self, index):
        self.bench.select(index)
        d = self.bench.selected
        self.view.device_name.setText(d.model if d and d.model else "Устройство не выбрано")
        text = {
            "device": "Телефон доступен. Можно получить характеристики.",
            "unauthorized": "Подтвердите USB-отладку на телефоне.",
            "offline": "Телефон offline. Переподключите кабель.",
        }
        self.view.device_note.setText(
            text.get(d.state, "Подключите телефон и обновите список.")
            if d
            else "Подключите телефон и обновите список."
        )
        fill(self.view.properties, [])
        self.bench.snapshot = None
        self.view.render(self.bench)

    def scan(self):
        self.bench.read()
        self.view.render(self.bench)

    def inspect(self):
        self.bench.inspect()
        self.view.render(self.bench)

    def recover(self):
        if (
            QMessageBox.question(
                self.view,
                "Восстановление очистки",
                "Убедитесь, что на телефоне больше нет ожидающего запроса установки: "
                "отмените его или дождитесь завершения. "
                "Удалить только наше проверенное приложение?",
            )
            != QMessageBox.StandardButton.Yes
        ):
            return
        self.bench.recover()
        self.view.render(self.bench)

    def start(self):
        if not self.view.consent.isChecked():
            return
        try:
            if self.bench.start(
                {code: mode.currentData() for code, mode in self.view.modes.items()}
            ):
                self.view.message(
                    "Подтвердите установку, затем согласие на телефоне. Результаты "
                    "поступят из Android API."
                )
        except Exception:
            self.view.show_error("OPERATION_FAILED")
        self.view.render(self.bench)

    def command(self, name, *args):
        self.bench.command(name, *args)

    def cancel_test(self):
        if not self.bench.session:
            return
        for a in self.bench.session.controller.records():
            if a.state not in {"FINISHED", "QUEUED", "CANCELLING"}:
                self.command("cancel_test", a.run_id)
                break

    def stop(self):
        self.bench.stop()

    def save(self):
        self.bench.settings.update(
            apk=self.view.apk_path.text().strip(), adb=self.view.adb_path.text().strip()
        )
        self.bench.job("settings", lambda: save_settings(self.bench.settings))

    def export(self):
        path, _ = QFileDialog.getSaveFileName(
            self.view, "Экспорт обезличенного отчёта", "inspection-report.json", "JSON (*.json)"
        )
        if path:
            self.bench.export(path)

    def poll(self):
        for name, data, error in self.bench.poll():
            if error:
                self.view.show_error(error)
                continue
            if name == "devices":
                selected_serial = self.bench.selected.serial if self.bench.selected else None
                self.view.adb_status.setText(
                    "ADB " + data[0] + " · устройств: " + str(len(data[1]))
                )
                self.view.devices.blockSignals(True)
                self.view.devices.clear()
                self.view.devices.addItem("Выберите устройство")
                for n, d in enumerate(data[1]):
                    state = {
                        "device": "подключён",
                        "unauthorized": "нужно разрешение",
                        "offline": "offline",
                    }.get(d.state, "недоступен")
                    self.view.devices.addItem(f"{d.model or 'Android'} · {state} · USB {n + 1}")
                match = next(
                    (i for i, d in enumerate(data[1]) if d.serial == selected_serial), None
                )
                self.view.devices.setCurrentIndex(match + 1 if match is not None else 0)
                self.view.devices.blockSignals(False)
                if match is not None:
                    self.select(match)
                elif not self.bench.report:
                    self.select(-1)
                else:
                    self.view.device_name.setText("Телефон не подключён")
                    fill(self.view.properties, [])
                    self.view.device_note.setText(
                        "Телефон отключён. Результат сохранён; "
                        "для очистки подключите тот же аппарат."
                    )
                self.view.message(
                    "Выберите телефон из списка."
                    if data[1]
                    else (
                        "Телефон не найден. Подключите data-кабель, разблокируйте устро"
                        "йство и разрешите USB-отладку."
                    )
                )
            elif name == "scan":
                fill(
                    self.view.properties,
                    [
                        (self._field(k), display(v["value"], v["unit"], v["reason_code"]))
                        for k, v in data["fields"].items()
                    ],
                )
                self.view.message(
                    "Характеристики получены. Отсутствующие параметры не заменяются нулём."
                )
            elif name == "apk":
                self.view.message(
                    f"Core APK {data['version']}: подпись и совместимость Android проверены."
                )
            elif name == "cleanup":
                self.view.message(
                    "Очистка завершена."
                    if data and all(r["status"] == "COMPLETE" for r in data)
                    else (
                        "Нет очистки для выбранного телефона либо"
                        " часть ресурсов ещё ожидает очистки."
                    )
                )
            elif name == "report":
                self.view.consent.setChecked(False)
                self.view.steps.setText("ПОДКЛЮЧЕНИЕ   →   ПОДГОТОВКА   →   ТЕСТЫ   →   ИТОГ")
                if data:
                    self.view.message(
                        "Сессия: "
                        + STATUS.get(data["status"], data["status"])
                        + ". Очистка: "
                        + STATUS.get(data["cleanup"]["status"], "Неизвестно")
                    )
            elif name == "export":
                self.view.message("Обезличенный технический отчёт сохранён.")
            elif name == "settings":
                self.view.message("Настройки сохранены для следующего запуска.")
        self.view.render(self.bench)
        if self.view.closing and not self.bench.busy and not self.bench.session:
            self.view.close()

    @staticmethod
    def _field(name):
        from .window import FIELDS

        return FIELDS.get(name, name)


def main(argv=None):
    app = QApplication.instance() or QApplication(argv or sys.argv)
    load_fonts(app)
    app.setStyle(QStyleFactory.create("Fusion"))
    app.setApplicationName("Inspection Bench")
    window = Window()
    Presenter(window)
    window.show()
    screen = window.screen().availableGeometry()
    frame = window.frameGeometry().height() - window.height()
    window.resize(min(1366, screen.width() - 12), min(820, screen.height() - frame - 12))
    return app.exec()


def load_fonts(app):
    """Use installed Windows fonts; offscreen Qt has no system font database."""
    from pathlib import Path

    from PySide6.QtGui import QColor, QFont, QFontDatabase, QPalette

    palette = QPalette()
    for role, color in {
        QPalette.ColorRole.Window: "#F2F7F4",
        QPalette.ColorRole.Base: "#FFFFFF",
        QPalette.ColorRole.AlternateBase: "#F6F9F7",
        QPalette.ColorRole.WindowText: "#172C23",
        QPalette.ColorRole.Text: "#172C23",
        QPalette.ColorRole.Button: "#FFFFFF",
        QPalette.ColorRole.ButtonText: "#172C23",
        QPalette.ColorRole.Highlight: "#DCFCE7",
        QPalette.ColorRole.HighlightedText: "#15803D",
    }.items():
        palette.setColor(role, QColor(color))
    app.setPalette(palette)

    for name in ("segoeui.ttf", "segoeuib.ttf"):
        path = Path("C:/Windows/Fonts") / name
        if path.is_file():
            QFontDatabase.addApplicationFont(str(path))
    app.setFont(QFont("Segoe UI", 10))
