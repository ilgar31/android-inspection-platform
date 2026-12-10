# R2-UI-01 — фактические проверки Windows Bench

10.12.2026, Windows x64, Python3.13.14, Qt/PySide6-Essentials6.12.1,
ADB35.0.2. Физический Redmi M2101K6G Android13/API33; установки/согласие и
USB-действия выполнял Ильгар. Технические критерии DONE, review интерфейса Ильгаром
PENDING; не приёмка заказчиком и не закрытие R2. ARCH REVIEW/Pixel8 Android16 сохранены.

[Полный перечень изменённых и новых файлов](changed-files.json).
Основной код: application/bench.py, gui/app.py, gui/window.py, gui/design.py;
узкие изменения core_session.py/apk.py/cli.py, один watchdog вызов Kotlin,
GUI/core тесты, launchers/harness, lock зависимостей и документация.

## Артефакты и автоматика

- [Core APK0.3.0/USB1.2](core-artifact.json), SHA256
  `6cc99e977302a2bb4eacbd1fe1805d19d9d3e7f973b0dd79b4dcf0cb497a745c`.
  Прежний core76ce… и debug/release0.2.0 сохранены в private baseline, не в Git.
- Python: **463 passed**, включая16 GUI/application тестов и регрессию прежних446.
  Проверены отсутствие/unauthorized/offline, смена выбора/stale responses,
  блокировка конфликтующих действий, отзывчивость/Stop, close, APK error,
  новое согласие, null, приватность вложенных значений, сохранение отчёта после USB loss.
- [173 JVM](jvm-tests.json):107 debug +11 legacy +55 core, 0 failures/errors/skipped.
  `scripts/build-release.ps1`: тесты, lint, сборки debug/legacy/core/probe успешны.
- [Android lint](android-lint.json):0 errors,22 warnings. Было23, устранён fixed-rate
  watchdog (DiscouragedApi). Остались AGPVersion3, ExportedProvider3,
  DataExtractionRules4, MissingIcon4, I18n6, StaticFieldLeak1, UnusedResources1.
  Exported provider необходим для ADB и защищён существующим signed bootstrap;
  UID shell сам по себе не авторизует сессию. Static owner хранит applicationContext,
  не Activity. Косметика/обновление AGP не входят в задачу; подавления lint не добавлялись.
- Ruff check/format, wheel build, установка wheel без зависимостей, pip check.
  [Версии/лицензии](dependencies.json), hash-lock и [условия поставки](../../../DEPENDENCIES_GUI.md).
  [Финальная сверка](verification.json):46 members wheel/source/installed совпадают,
  10 core reports валидны, raw serial в JSON отсутствует; portable runtime используется.
- [start-gui.cmd](launcher.json): настоящий запуск отдельного окна через launcher и закрытие.
  Исправлена обработка UTF8/CRLF в cmd. [Процессный масштаб100%](scale-100.json),
  [125%](scale-125.json), [150%](scale-150.json): реальные Windows Widgets,
  footer Stop/Finish доступен. Настройки DPI Windows глобально не менялись.

## Физические сценарии GUI

Windows-нажатия выполнялись Qt harness по тем же кнопкам Presenter; ADB/измерения
не подменялись. Выбор пути экспорта в harness автоматический, диалог выбора файла
доступен в обычном GUI. Даты в JSON — UTC; заголовок отчёта — московская дата.

| Сценарий | Фактический результат | Evidence |
| --- | --- | --- |
| Scan/install/согласие/два теста/retry | battery#1, memory#1, battery#2; COMPLETE, cleanup COMPLETE; экспорт | [Roundtrip](gui-roundtrip-real.json), [экспорт](technical-export-real.json) |
| Ручной + интерактивный | Реально сообщённый заряд100%, источник operator.reported; остальные неснятые поля null. Настоящее чтение RAM после нажатия; PARTIAL, cleanup COMPLETE | [Manual](gui-manual-real.json), [экспорт](technical-export-manual-real.json) |
| Отмена отдельного теста | Memory CANCELLED/operator_cancelled, обе battery-попытки MEASURED; PARTIAL, cleanup COMPLETE | [Cancel](gui-cancel-real.json), [экспорт](technical-export-cancel-real.json) |
| Общий Windows Stop | CANCELLED, незапущенная RAM не получила измерений, cleanup COMPLETE | [Stop](gui-stop-real.json) |
| Потеря USB | INTERRUPTED/CONNECTION_LOST, незавершённая попытка без выдуманного результата; cleanup PENDING | [USB loss](gui-usb-loss-real.json) |
| Возврат того же Redmi, отдельная GUI-очистка | После первой неудачной попытки DEVICE_NOT_FOUND повторная очистка COMPLETE; новая диагностика не запускалась | [Recovery](gui-usb-recovery-real.json), [экспорт с отдельным recovery](technical-export-usb-recovery-real.json) |
| Закрытие окна до согласия | Отмена без измерений, cleanup COMPLETE, окно действительно закрыто за6,37s | [Close](gui-close-real.json) |
| Финальный аудит | Наш core package отсутствует, reverse0, receipts0, locks0 | [Audit](cleanup-audit.json) |

Первая попытка recovery не засчитывалась: harness сохранил null и GUI показал
DEVICE_NOT_FOUND. Телефон снова обнаружен, отдельный запуск восстановил очистку.
Автотест close первоначально зависал на offscreen модальном диалоге: прогон прерван,
подтверждение диалога в unit-тесте изолировано; реальный диалог/закрытие уже проверены
отдельным Windows/Redmi-циклом. Это не подмена аппаратного evidence.

## Настоящие screenshots

Ниже — QWidget.grab из запущенного Windows GUI с настоящим ADB/Redmi, без рисования
или редактирования снимков. Raw serial скрыт в интерфейсе до capture. Названия модели
и технические характеристики сохранены. Процессные масштабы явно помечены.

| Экран | Снимок |
| --- | --- |
| Главное окно, телефон действительно отключён | [USB no phone](usb-no-phone-real.png) |
| Подключённое устройство, 1366×710/DPR1 | [Connected](current-connected-100.png) |
| Карточка характеристик | [1366px](current-characteristics-100.png), [полный вид](cancel-characteristics-real.png) |
| Ожидание согласия/процесс | [Process](manual-process-real.png), [USB interactive wait](usb-awaiting-usb-real.png) |
| Результаты реальных измерений | [Results](cancel-results-real.png) |
| История попыток | [Attempts](cancel-attempt-history-real.png) |
| Итог | [Final](stop-final-real.png) |
| Настройки | [Settings](current-settings-100.png) |
| Масштаб125/150% | [125](current-connected-125.png), [150](current-connected-150.png) |
| Очистка после возврата USB | [Recovery](usb-recovery-real.png) |

В `preliminary/` оставлены ранние снимки с ошибкой фоновой palette/шрифтов,
исправленной до итоговых запусков. Они не являются финальным дизайном.
Некоторые физические снимки предшествуют финальным уточнениям отображения причин null,
счётчика событий и сброса PC-checkbox; измерения/протокол не менялись.

## Воспроизведение и ограничения

[Запуск и действия оператора](../../../../README.md#windows-gui--r2-ui-01).
Светлая тема реализована, dark/system отложены по согласованному приоритету.
Нет стоимости, грейда, центральной истории и серверной БД. Настройки — только локальные пути.
Runtime в .venv — developer bundle; коммерческий установщик/production key не готовы.
Не заявляется полная физическая исправность батареи/RAM.

NOT_RUN: Pixel8 Android16, второй Windows-ПК, физическая пара телефонов именно в новом GUI,
реальный offline/ошибка драйвера, системная смена DPI всех мониторов. Multiple/offline
проверены автоматически; прежние аппаратные результаты не выдаются за новый GUI-прогон.
ARCH Pixel остаётся обязательным до совместной демонстрации R1+R2.
UI-02, MVP05–09, сервер/БД и R3/R4 не начинались. Commit/push/tag не выполнялись.
