# Android Inspection Platform — стенд R1 и документация v1.3

Внутренняя self-hosted система диагностики и оценки Android-смартфонов для нескольких торговых точек. Реализованы каркас MVP-01 и базовый read-only ADB-скан MVP-03. Физическая приёмка MVP-03 пока не завершена: нет второго телефона для проверки изоляции. Это стенд разработки, не готовый продукт и не offline-режим. APK-обмен MVP-04 не реализован.

## USB/ADB и базовые характеристики — MVP-03

Подключать только согласованный тестовый Android с разрешения владельца. Используйте
кабель с передачей данных. Разблокируйте телефон, включите штатную USB-отладку и
подтвердите RSA-запрос на его экране. Не обходите MDM/PIN/OEM-ограничения и не
отключайте защиту ради подключения. APK не устанавливается, файлы владельца,
аккаунты и IMEI не читаются. Нагрузка, сервер и рабочая приёмка отсутствуют.

Из корня проекта в PowerShell — собрать и установить актуальный CLI в `.venv`:

```powershell
Set-Location 'C:\Users\Mi\Projects\android-inspection-platform'
.\.venv\Scripts\python.exe -m build --wheel --no-isolation
.\.venv\Scripts\python.exe -m pip install --no-deps --force-reinstall dist/android_inspection_r1-0.1.0-py3-none-any.whl
.\.venv\Scripts\python.exe -m desktop_bench adb doctor
.\.venv\Scripts\python.exe -m desktop_bench adb devices --show-serials
```

ADB ищется в явно переданном `--adb-path`, затем ANDROID_HOME/ANDROID_SDK_ROOT,
стандартном `%LOCALAPPDATA%/Android/Sdk/platform-tools` и PATH. На проверенном ПК
это SDK Platform Tools 35.0.2. Установки/изменения глобального PATH нет. По умолчанию
используется локальный ADB-сервер `127.0.0.1:5037`. Для другого совместимого сервера
передать `--server-port 5137` каждой команде. Неподдерживаемый сервис/конфликт версии
даёт явную ошибку, а не автоматическое завершение чужого сервера; свободный порт
может занять штатно запускаемый ADB daemon. Автоматического reconnect/restart нет.

Если нужно явно указать путь:

```powershell
.\.venv\Scripts\python.exe -m desktop_bench adb doctor --adb-path "$env:LOCALAPPDATA\Android\Sdk\platform-tools\adb.exe"
```

Скопируйте **локально** serial нужного телефона из `devices --show-serials` и выполните:

```powershell
$phoneSerial = Read-Host 'Serial выбранного тестового телефона'
.\.venv\Scripts\python.exe -m desktop_bench adb scan --serial $phoneSerial
.\.venv\Scripts\python.exe -m desktop_bench adb scan --serial $phoneSerial --json
```

При одном устройстве можно опустить `--serial`; при нескольких выбор обязателен.
Не отправляйте полный serial в чат/репозиторий. По умолчанию в списке он маскируется;
снимок JSON вовсе не содержит serial. Известные сетевые ADB transport и эмуляторы
отклоняются. На Windows `get-devpath` может быть `unknown`: признак `usb_candidate`
не является самостоятельным доказательством USB, физическое подключение подтверждает
оператор. Windows PnP в doctor показывает ограниченные подсказки MTP/ADB, VID/PID и
код ошибки драйвера без Instance ID. Пустой список ADB не означает отсутствия USB;
PnP-запись также не гарантирует авторизованный доступ ADB.

| Состояние / результат | Что делать / значение |
| --- | --- |
| NO_DEVICES | Проверить data-кабель, разблокировку, штатную USB-отладку; посмотреть doctor/PnP |
| unauthorized | Подтвердить RSA-запрос на телефоне; до этого скан заблокирован |
| offline | Переподключить кабель, повторить; автоматического перезапуска ADB нет |
| Несколько телефонов | Выбрать точный serial; без выбора команды чтения не запускаются |
| COMPLETE | Все поля доступны; это полнота показаний, не PASS исправности |
| PARTIAL | Есть null/UNKNOWN/ERROR с источником и причиной; недоступный override экрана нормален |
| INTERRUPTED | Кабель/доступ/transport изменились или истёк общий таймаут; другой аппарат не выбирается |

Вывод содержит производителя, бренд, модель/код устройства, Android/API,
прошивку/патч, SoC/платформу/ABI, RAM, общий/доступный объём файловой системы /data,
разрешение physical/override и текущие заряд/температуру/напряжение батареи.
RAM и /data — доступные системе объёмы, не рекламная конфигурация. Заряд не равен
SOH. Неполученное поле остаётся `null`; нет автоматического заключения PASS/FAIL.
Источник, единица, время, evidence reference и причина доступны в JSON. Контракт
`DeviceSnapshot 1.0.0` добавлен отдельно; USB message v1 не изменён.

Таймаут команды по умолчанию 5 с, общий бюджет чтения после выбора — 60 с:

```powershell
.\.venv\Scripts\python.exe -m desktop_bench adb scan --serial $phoneSerial --timeout 5 --scan-timeout 60
```

Каждый ответ ограничен 65 536 байт; список и чтения адресуются явному серверу,
а чтения — выбранному transport_id с повторной проверкой до/после. При прерывании
неподтверждённое чтение отбрасывается, уже подтверждённые поля остаются в снимке.
Exit: 0 — COMPLETE/PARTIAL (смотрите поля), 2 — скан не начат/ошибка контракта,
3 — INTERRUPTED, 130 — Ctrl+C. Файлы автоматически не сохраняются.

Автоматическая регрессия без телефона: `.\scripts\check.ps1 -PythonOnly`.
Полная регрессия с Android-сборкой — команда ниже из MVP-01. Моки доступны только
в pytest, в CLI нет simulated-device режима.

### Обязательная физическая приёмка MVP-03

На Pixel 8 подтверждены скан, отказ unauthorized, восстановление доступа и
прерывание чтения при отключении. Обезличенные результаты —
`docs/progress/evidence/mvp-03/`; точные команды/результаты — BUILD_LOG.
Два физических телефона и изоляция их команд ещё **NOT_RUN**, поэтому MVP-03 REVIEW.
На следующей проверке с двумя разрешёнными тестовыми аппаратами:

1. `adb devices --show-serials` в нашем CLI: видны оба устройства.
2. `adb scan` без serial: MULTIPLE_DEVICES, exit 2, чтения не начинаются.
3. `adb scan --serial <первый>`: характеристики первого; затем отдельно второго.
4. Отключить выбранный аппарат во время скана: INTERRUPTED, без результатов второго.

Для повторной проверки unauthorized оператор штатно отзывает разрешения USB-отладки
на тестовом телефоне, переподключает его, оставляет RSA-запрос неподтверждённым,
проверяет `adb scan` (DEVICE_UNAUTHORIZED, exit 2), затем подтверждает запрос и
повторяет скан. Отзыв убирает ранее сохранённое доверие к компьютерам; выполняется
только по согласованию владельца, без команд изменения защиты от Bench.
После работы можно штатно отозвать доверие/выключить USB-отладку на телефоне.

Серийные номера/сырые dumps в evidence не сохранять. Для нового обезличенного
JSON использовать `adb scan --json` нашего CLI и проверить отсутствие приватных
полей перед добавлением. Реальный offline/ошибка драйвера и другие OEM пока
проверены только автоматическими сценариями, универсальная совместимость не заявлена.

## Запуск каркаса MVP-01

Проверенное окружение и ограничения: [журнал](docs/progress/BUILD_LOG.md).
Зависимости и лицензии: [реестр](docs/DEPENDENCIES.md).
Схема, nullable-поля, источники и правила USB-сессии: [контракт v1](packages/contracts/README.md).

Из корня репозитория в PowerShell (Windows x64, CPython 3.13):

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --require-hashes -r requirements-dev.lock
.\.venv\Scripts\python.exe -m build --wheel --no-isolation
.\.venv\Scripts\python.exe -m pip install --no-deps dist/android_inspection_r1-0.1.0-py3-none-any.whl
.\.venv\Scripts\python.exe -m desktop_bench --version
.\.venv\Scripts\python.exe -m desktop_bench packages/contracts/fixtures/measured.synthetic.json
```

Ожидается `VALID_CONTRACT (not a device test)`, а не результат проверки телефона.
CLI читает только явно указанный технический JSON и не печатает его содержимое.
Можно передать `--session <UUID>` для проверки принадлежности сообщения;
это не аутентификация USB. Невалидный контракт/ошибка чтения — exit 2.
Все fixtures синтетические и не являются аппаратными доказательствами.

Полная проверка MVP-01:

```powershell
.\scripts\check.ps1 -JdkPath 'C:\Program Files\Android\Android Studio\jbr' -SdkPath "$env:LOCALAPPDATA\Android\Sdk"
```

Пути выше соответствуют проверенному ПК; на другом ПК передать свои пути к JDK 21
и SDK. Нужны Android Platform 35 и Build Tools 35.0.1. Глобальный `JAVA_HOME`/PATH
скрипт не меняет. Автоматическая установка SDK отключена. Первая сборка загружает
закреплённые Gradle/Maven-зависимости; это не сбор рыночных данных.
Для одних Python-проверок: `.\scripts\check.ps1 -PythonOnly` — Android будет `NOT_RUN`.

Отдельно из `apps/android-diagnostics`, после настройки переменных **текущего процесса**:

```powershell
.\gradlew.bat --no-daemon --console=plain clean testDebugUnitTest lintDebug assembleDebug
```

APK: `apps/android-diagnostics/app/build/outputs/apk/debug/app-debug.apk`.
Это debug-каркас с единственным техническим экраном, без разрешений, USB, измерений,
служб и рабочей авторизации. Установка/запуск на телефоне этими командами не выполняются.
Debug-ключ не является согласованным ключом поставки; ключи остаются вне Git.
JUnit XML: `app/build/test-results/testDebugUnitTest/`; lint: `app/build/reports/`.

Python wheel: `dist/`; окружения, кэши, APK и ключи игнорируются Git.
После изменения контракта намеренно экспортировать схему командой
`.\.venv\Scripts\python.exe scripts/export-schema.py` из корня проекта,
согласовав версию и обновив общие примеры Python/Kotlin. Проверки схему не переписывают.

## Начать здесь

1. Открыть распакованный корень проекта в Codex локально. Прочитать [START_HERE](START_HERE.md) и [AGENTS.md](AGENTS.md).
2. Источник текущего состояния — [CURRENT_STAGE.md](CURRENT_STAGE.md); порядок — [PLANS.md](PLANS.md) и [четыре рубежа](docs/37_MILESTONES_DECEMBER.md). MVP-01 завершён; MVP-03 ожидает завершения физической приёмки, ни один рубеж не принят.
3. Использовать [PROMPTS.md](PROMPTS.md). Работать только с одним текущим рубежом и одной задачей; R1 — APK, USB и характеристики + исследование цен. R2 — диагностика. R3 — сервер, БД, каталог и цена. R4 — интерфейс, интеграция, испытания и исправления.
4. После каждого рубежа демонстрация Денису, запись [протокола](docs/templates/milestone_review.md) и явное разрешение Ильгара на переход. Сроки и оплата не подтверждены. Цель презентации — 20–22 декабря после готовности R4.

**Ключевое уточнение:** никакие платные API, подписки или базы объявлений не допускаются. Бесплатный автоматический доступ к кандидатам ещё не подтверждён. Это исследовательская зависимость, а не реализованная интеграция. Система не работает офлайн; iPhone, ноутбуки/ПК и учётные интеграции исключены.

## Индекс документов

| Файл | Назначение |
| --- | --- |
| [00_PROJECT_OVERVIEW.md](docs/00_PROJECT_OVERVIEW.md) | Обзор и границы проекта |
| [01_FULL_REQUIREMENTS.md](docs/01_FULL_REQUIREMENTS.md) | Полное техническое задание |
| [02_FUNCTIONAL_PARITY_MATRIX.md](docs/02_FUNCTIONAL_PARITY_MATRIX.md) | Матрица соответствия референсу |
| [03_SYSTEM_ARCHITECTURE.md](docs/03_SYSTEM_ARCHITECTURE.md) | Архитектура системы |
| [04_TECH_STACK.md](docs/04_TECH_STACK.md) | Технологический стек |
| [05_DATABASE_SCHEMA.md](docs/05_DATABASE_SCHEMA.md) | База данных и целостность |
| [06_API_SPECIFICATION.md](docs/06_API_SPECIFICATION.md) | API и контракты |
| [07_UI_UX_DESIGN_SYSTEM.md](docs/07_UI_UX_DESIGN_SYSTEM.md) | Дизайн-система и макеты |
| [08_WEB_CONTROL.md](docs/08_WEB_CONTROL.md) | Веб-кабинет |
| [09_DESKTOP_BENCH.md](docs/09_DESKTOP_BENCH.md) | Windows-приложение |
| [10_ANDROID_APPLICATION.md](docs/10_ANDROID_APPLICATION.md) | Мобильное приложение |
| [11_ADB_USB_INTEGRATION.md](docs/11_ADB_USB_INTEGRATION.md) | USB, драйверы и ADB |
| [12_DIAGNOSTIC_ALGORITHMS.md](docs/12_DIAGNOSTIC_ALGORITHMS.md) | Диагностические алгоритмы |
| [13_DEVICE_SECURITY_CHECKS.md](docs/13_DEVICE_SECURITY_CHECKS.md) | Блокировки и признаки подлинности |
| [14_BODY_DEFECTS.md](docs/14_BODY_DEFECTS.md) | Карта дефектов корпуса |
| [15_DEVICE_CATALOG.md](docs/15_DEVICE_CATALOG.md) | Каталог моделей |
| [16_MARKET_PRICE_ENGINE.md](docs/16_MARKET_PRICE_ENGINE.md) | Бесплатный механизм рыночных цен |
| [17_PRICING_AND_GRADING.md](docs/17_PRICING_AND_GRADING.md) | Ценообразование и грейдинг |
| [18_APPLICATIONS_AND_REPORTS.md](docs/18_APPLICATIONS_AND_REPORTS.md) | Заявки и отчётность |
| [19_ROLES_AND_PERMISSIONS.md](docs/19_ROLES_AND_PERMISSIONS.md) | Роли и рабочие места |
| [20_ONLINE_CONNECTIVITY.md](docs/20_ONLINE_CONNECTIVITY.md) | Онлайн-режим и восстановление связи |
| [21_SECURITY_AND_PRIVACY.md](docs/21_SECURITY_AND_PRIVACY.md) | Безопасность и конфиденциальность |
| [22_DEPLOYMENT.md](docs/22_DEPLOYMENT.md) | Развёртывание и эксплуатация |
| [23_TESTING_AND_ACCEPTANCE.md](docs/23_TESTING_AND_ACCEPTANCE.md) | Тестирование и приёмка |
| [24_DEVELOPMENT_ROADMAP.md](docs/24_DEVELOPMENT_ROADMAP.md) | План разработки |
| [25_OWNER_MANUAL.md](docs/25_OWNER_MANUAL.md) | Проект инструкции владельца |
| [26_OPERATOR_MANUAL.md](docs/26_OPERATOR_MANUAL.md) | Проект инструкции приёмщика |
| [27_ADMIN_MANUAL.md](docs/27_ADMIN_MANUAL.md) | Проект инструкции администратора |
| [28_TROUBLESHOOTING.md](docs/28_TROUBLESHOOTING.md) | Устранение ошибок |
| [29_ANDROID_COMPATIBILITY.md](docs/29_ANDROID_COMPATIBILITY.md) | Совместимость Android |
| [30_STRESS_TESTS.md](docs/30_STRESS_TESTS.md) | Нагрузочная диагностика |
| [35_SOURCES_AND_LIMITATIONS.md](docs/35_SOURCES_AND_LIMITATIONS.md) | Источники и ограничения |
| [31_MARKET_SOURCE_POC.md](docs/31_MARKET_SOURCE_POC.md) | R1. Исследование бесплатного автоматического сбора цен |
| [32_IMPLEMENTATION_BACKLOG.md](docs/32_IMPLEMENTATION_BACKLOG.md) | Backlog разработки |
| [33_ARCHITECTURE_DECISIONS.md](docs/33_ARCHITECTURE_DECISIONS.md) | Журнал архитектурных решений (ADR) |
| [34_RELEASE_CHECKLIST.md](docs/34_RELEASE_CHECKLIST.md) | Контроль выпуска и передачи заказчику |

| [36_MVP_SCOPE.md](docs/36_MVP_SCOPE.md) | Границы первого релиза и отложенные функции |
| [37_MILESTONES_DECEMBER.md](docs/37_MILESTONES_DECEMBER.md) | Четыре рубежа и демонстрации |
| [38_MVP_BACKLOG.md](docs/38_MVP_BACKLOG.md) | Исполнимые задачи MVP по рубежам |
| [39_MVP_ACCEPTANCE.md](docs/39_MVP_ACCEPTANCE.md) | Проверки и сценарий презентации |
| [40_COMMUNICATION_AND_CHANGE_CONTROL.md](docs/40_COMMUNICATION_AND_CHANGE_CONTROL.md) | Коммуникация, эскалация и согласование изменений |

## Управление разработкой

- [PLANS.md](PLANS.md) — канонический порядок этапов и ссылки на их задания.
- [CURRENT_STAGE.md](CURRENT_STAGE.md) — состояние задач и ручной шлюз.
- [PROMPTS.md](PROMPTS.md) — готовые запросы для Codex.
- [docs/stages/](docs/stages/) — четыре рабочих задания с проверками и границами.
- [docs/progress/BUILD_LOG.md](docs/progress/BUILD_LOG.md) — журнал проверяемых результатов.
- [docs/41_DOCUMENTATION_AUDIT.md](docs/41_DOCUMENTATION_AUDIT.md) — изменения и открытые вопросы редакции.

## Дополнительные материалы

- `docs/assets/` — 19 схем, графиков и макетов из ТЗ. Статические иллюстрации; не скриншоты готовой системы.
- `docs/templates/market_sources.csv` — реестр источников и допусков.
- `docs/templates/poc_result.md` — протокол эксперимента.
- `docs/templates/android_compatibility.csv` — реестр тестов по устройствам.
- `docs/templates/acceptance_results.csv` — 24 приёмочных сценария, все NOT_RUN.
- [CHANGELOG.md](CHANGELOG.md) — изменения требований.

[Протокол рубежа](docs/templates/milestone_review.md) — шаблон для созвонов.

Полное ТЗ — каноническая спецификация конечного продукта, тематические файлы воспроизводят его разделы. Дополнительные документы уточняют порядок реализации и проверки, не заменяя требования. При изменениях обновлять все копии. Номера исходных разделов сохранены. Проектные численные пороги и рабочие названия не означают, что они подтверждены на оборудовании.
