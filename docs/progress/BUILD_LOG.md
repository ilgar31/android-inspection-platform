# Журнал разработки

Журнал фактических проверок. С MVP-03 есть базовые read-only испытания Pixel 8. Ни одна запись не должна содержать реальные IMEI, личные аккаунты, пароли или ключи.

## 2026-12-07 — R1 — MVP-01

- Исполнитель: Codex; план MVP-01 явно подтверждён Ильгаром в чате. Только MVP-01, без перехода к MVP-03/04 или R2.
- Исходное состояние: ветка `main`, HEAD `c3e9300`; рабочее дерево до реализации чистое. Реализация остаётся незакоммиченной. Commit/push/tag не выполнялись.
- Итог: **MVP-01 DONE** по критериям сборки каркаса и валидации контрактов. R1 остаётся IN_PROGRESS, следующий этап не открыт. Остальные задачи не изменены.

### Файлы и реализованный объём

- `apps/desktop-bench/`: минимальный Python CLI валидации явно указанного JSON; нет обнаружения устройств, ADB, listener, рабочей авторизации или приёмки.
- `apps/android-diagnostics/`: один Kotlin Android-модуль, технический Activity с сообщением об отсутствии USB/измерений, без permissions и служб; Gradle wrapper, version catalog, lock и checksum verification metadata. Отдельных модулей на будущее нет.
- `packages/contracts/`: типизированные Python/Kotlin сообщения v1.0.0, экспортируемая JSON Schema, nullable-показания, источник/версия/способ/evidence, попытка и идентификаторы; правила session attribution, общие синтетические fixtures и негативные случаи.
- `.python-version`, `pyproject.toml`, `requirements-dev.in/lock`, `.gitignore`, `.gitattributes`, `scripts/check.ps1`, `scripts/export-schema.py`, `scripts/lock-python.py`: версии, изолированная сборка и проверки.
- `README.md`, `docs/DEPENDENCIES.md`, `docs/DEPENDENCIES_ANDROID.csv`, `CURRENT_STAGE.md`, этот журнал: воспроизведение, версии, лицензии, факты и ограничения.
- Реализация USB/токенов/expiry/replay/cleanup отсутствует: правила зафиксированы в `packages/contracts/README.md`, их исполнение относится к MVP-04. Проверка expected_session_id не объявляется аутентификацией.

### Окружение и зависимости

- Windows 11 Home x64 (10.0.26300), Git 2.46.1.windows.1, CPython 3.13.14.
- Python `.venv` в репозитории; 21 закреплённый wheel скачан в игнорируемый `.cache/wheels` и установлен только в `.venv` командой `python -m pip install --no-index --find-links .cache/wheels --require-hashes -r requirements-dev.lock` (exit 0). Системные Python-пакеты не менялись.
- Для сборочного процесса использованы JBR 21.0.4 из Android Studio и существующий SDK: compile/target 35, minSdk 26, Build Tools 35.0.1. Gradle 8.9, AGP 8.7.3, Kotlin 2.2.10, kotlinx serialization 1.9.0, JVM target 17. Глобальные JAVA_HOME/PATH не менялись; автоматическая установка SDK отключена.
- Официальный wrapper JAR проверен по опубликованной SHA-256; ZIP checksum закреплена в properties. Gradle/Maven-зависимости загружены в пользовательский кэш сборщика. Работающий сторонний ADB не запускался/не останавливался/не перенастраивался.
- Бесплатные ценовые источники не исследовались и не опрашивались; внешних записей/деплоя не было.

### Запущенные проверки и фактический результат

Команды Python ниже выполнялись через `.venv/Scripts/python.exe` из корня:

| Команда / сценарий | Факт |
| --- | --- |
| `-m ruff check .` | exit 0, All checks passed |
| `-m ruff format --check .` | exit 0, 10 файлов отформатированы |
| `-m pytest` | exit 0, **78 passed**; 60 общих контрактных случаев, 12 raw-wire случаев, проверки границ/даты/сессии/CLI/schema drift |
| `-m build --wheel --no-isolation` | exit 0, wheel собран, JSON Schema включена; предупреждение setuptools о v1 исправлено явным включением подпакета |
| `-m pip install --no-deps --force-reinstall dist/android_inspection_r1-0.1.0-py3-none-any.whl` | exit 0; установлен собранный wheel в проектную `.venv` |
| `-m pip check` | exit 0, No broken requirements found |
| `-m desktop_bench --version` | exit 0, `0.1.0 / protocol 1.0.0` |
| `-m desktop_bench packages/contracts/fixtures/measured.synthetic.json` и console entry point | exit 0, `VALID_CONTRACT (not a device test)` |
| CLI из `.cache` (вне исходников) | exit 0, пакеты загружены из `.venv/Lib/site-packages`; fixture валидна |
| `gradlew.bat --no-daemon --console=plain --write-locks --write-verification-metadata sha256 clean testDebugUnitTest lintDebug assembleDebug` | exit 0, BUILD SUCCESSFUL, 5m26s; первичная фиксация зависимостей |
| `scripts/check.ps1 -JdkPath 'C:\Program Files\Android\Android Studio\jbr' -SdkPath <existing SDK>` | exit 0; Python checks + wheel + повторный Android clean/test/lint/assemble без обновления lock/verification metadata; Android BUILD SUCCESSFUL 1m7s, 50 задач выполнены |
| Kotlin/JVM JUnit XML | **74 tests, 0 failures, 0 errors, 0 skipped** (72 общих случая + 2 boundary/safe-error tests) |
| Android lint | **0 ошибок, 5 предупреждений**: AndroidGradlePluginVersion ×3, DataExtractionRules, MissingApplicationIcon |
| SDK `apksigner.bat verify <debug APK>` | exit 0; подпись debug APK корректна, не подтверждение ключа поставки |
| SDK `aapt2.exe dump permissions <debug APK>` | exit 0; package `org.androidinspection.diagnostics`, uses-permission отсутствуют |
| Wheel inspection | schema в wheel совпадает с исходной; приватных ключей в wheel нет |
| `git diff --check` | exit 0; только информационные предупреждения Git об LF/CRLF |

Первый Python-прогон: 77/78. Обнаружено, что jsonschema без optional RFC3339 extra пропускала проверку календарной даты. Добавлен явный UTC format checker, тест повторён: 78/78. Невалидные данные не исправляются в «успешный» результат.

Проверены: неизвестные nullable-поля, невозможность PASS без показания/provenance/criterion, неизвестные поля/версии/типы, неверные диапазоны, quoted/bool numbers, некорректная дата, дубликаты JSON-ключей, NaN/Infinity, превышение размера, invalid UTF-8, несовпадение сессии, отсутствие входных данных в безопасных сообщениях ошибок. Синтетические значения не выдаются за результат телефона.

### Локальные артефакты и evidence

Артефакты игнорируются Git; хеши идентифицируют именно проверенные локальные файлы. Повторная ZIP/APK-сборка может менять timestamp/debug-подпись; побайтовая воспроизводимость не заявлена.

| Артефакт | Размер, bytes | SHA-256 |
| --- | --- | --- |
| `dist/android_inspection_r1-0.1.0-py3-none-any.whl` | 8448 | `8b9256588223e9636d6dbc1c3a6216e0130a9c2e056fb3c55adc83d17d8444cb` |
| `apps/android-diagnostics/app/build/outputs/apk/debug/app-debug.apk` | 1109284 | `5617818b99a711648b34f3a020bd026cc09dd46c9b303d043f235bf1a927b67d` |
| `packages/contracts/src/inspection_contracts/v1/message.schema.json` | 17286 | `604b744205be818e685e848ef0ee765be0ae1872772f0fcc594aa5166d1214ee` |

JUnit XML: `apps/android-diagnostics/app/build/test-results/testDebugUnitTest/TEST-*.xml`.
Lint: `apps/android-diagnostics/app/build/reports/lint-results-debug.xml` и `.html`.
Команды полного воспроизведения приведены в README; `scripts/check.ps1 -PythonOnly` явно оставляет Android NOT_RUN.

### Что не проверено / ограничения / следующий шаг

- Телефон не подключался и не опрашивался; установка/экран APK на устройстве, USB/ADB, unauthorized, disconnect, токен, реальный roundtrip и cleanup **NOT_RUN**, относятся к MVP-03/04. MA-03/05/12 аппаратно не закрыты. До выбора соответствующей задачи операторских аппаратных действий нет.
- Не проверены другой Windows-ПК, Python 3.12/другие платформы, физическая совместимость Android 8–16+, release-сборка и ключ поставки.
- Пять предупреждений lint перечислены выше; критических ошибок сборки/контракта не осталось. Правила переноса данных и значок проверить до поставки; в текущем APK нет permissions и сохраняемых клиентских данных, allowBackup=false.
- Реестр лицензий фиксирует фактические версии и metadata. У 55/269 Maven-компонентов (включая инструменты сборки) нет прямого license-тега в POM; наследуемые лицензии/third-party notices подлежат проверке перед распространением. Правовая готовность поставки не заявлена.
- Blocker MVP-01: нет. Это не готовность R1 к демонстрации. Полный CORE-01/02 не закрыт.
- Следующий шаг: дождаться отдельного выбора/разрешения Ильгара на MVP-03 в пределах R1. MVP-02/03/04 не начаты; переход к R2 запрещён до отдельного допуска.

## 2026-12-07 — R1 — MVP-03

- Исполнитель: Codex; Ильгар подтвердил план MVP-03 и разрешил базовый read-only скан своего подключённого тестового Android. Для USB disconnect и отзыва/повторного подтверждения доверия действия выполнял сам владелец.
- Исходное состояние: `main`, HEAD `c3e9300`; MVP-01 уже в Git index, unstaged изменений в начале не было. Существующий index не менялся, commit/push/tag не выполнялись.
- Итог: **MVP-03 REVIEW**, не DONE. Реализация готова и автоматические проверки проходят; реальный скан, unauthorized, восстановление и disconnect на Pixel подтверждены. Обязательная физическая изоляция двух аппаратов NOT_RUN: Ильгар сообщил об отсутствии второго телефона. R1 IN_PROGRESS, MVP-04 не начат.

### Изменённые / добавленные файлы

- `apps/desktop-bench/src/desktop_bench/adb/{client,process,parsers,scan,windows,cli}.py`, `__init__.py`: обнаружение ADB, локальный сервер, список/выбор устройства, transport-bound allowlist чтений, лимиты/таймауты/ошибки, базовый скан, PnP-подсказки и технический CLI.
- `apps/desktop-bench/src/desktop_bench/cli.py`: dispatch `adb` без удаления прежней валидации файла; UTF-8 stdout/stderr для Windows pipes.
- `packages/contracts/src/inspection_contracts/device_snapshot.py`, `v1/device-snapshot.schema.json`, `fixtures/device-snapshot.synthetic.json`, `tests/test_device_snapshot.py`: отдельный типизированный DeviceSnapshot 1.0.0. Исходный USB-протокол v1 не изменён.
- `apps/desktop-bench/tests/adb_fakes.py`, `test_adb_{client,cli,scan,parsers,process,server,windows}.py`: синтетические ответы ADB и реальные проверки ограниченного subprocess на дочернем Python без устройства. FakeRunner существует только в тестах, не в runtime CLI.
- `pyproject.toml`: упаковка подпакета desktop_bench.adb; `scripts/export-schema.py`: дополнительная схема. Существующий USB JSON Schema совпадает с index после нормализации LF/CRLF.
- `README.md`, `packages/contracts/README.md`, `docs/DEPENDENCIES.md`, `CURRENT_STAGE.md`, этот журнал, `docs/progress/evidence/mvp-03/`: команды, контракт, статус и обезличенные доказательства.

### Реализованное поведение и ограничения

- Поиск ADB: --adb-path → ANDROID_HOME/ANDROID_SDK_ROOT → стандартный Windows SDK → PATH. Проверка версии, явный loopback host/порт. Не изменяются глобальный PATH, SDK, драйверы или чужие процессы. На занятом порту read-only `host:version` проверяет совместимость до вызова ADB; несовместимый сервер не завершается. Отсутствующий сервер ADB может штатно запуститься на выбранном свободном порту.
- Все операции: аргументы без Windows shell, allowlist из отдельных getprop и cat /proc/meminfo, df -k /data, wm size, dumpsys battery; stdin закрыт, таймаут команды 5 с, вывод stdout+stderr ограничен 65 536 bytes. Общий бюджет чтения после выбора 60 с. Нет произвольного shell, root, reconnect, kill-server, установки/удаления APK, изменения батареи или пользовательских данных.
- Один выбранный transport_id, проверка serial/transport/model/product/device до и после каждого чтения. При исчезновении/смене — остановка без fallback на другой аппарат. Неподтверждённое чтение отбрасывается, уже подтверждённые поля остаются. Известные network/emulator serial отклоняются; `usb_candidate` не объявляется доказанным USB, поскольку Windows get-devpath может вернуть unknown.
- JSON не содержит serial; в списке serial замаскирован, полный вывод только --show-serials по запросу оператора. PnP не экспортирует Instance ID. Данные не сохраняются автоматически; evidence записан явно при этой проверке.
- Данные производителя/бренда/модели/кода, Android/API, прошивки/патча, SoC/platform/ABI, RAM, /data, экрана и базовой батареи валидируются. У каждого поля source/time/unit/status/evidence/reason. Нет значения → null, нет PASS/FAIL. Заряд ≠ SOH. Byte counts и RAM — видимые ОС объёмы, не рекламная конфигурация.
- PARTIAL с недоступным override разрешения — ожидаемо; это не ошибка транспорта и не вывод об исправности.

### Автоматические проверки — фактические команды и результаты

| Команда / сценарий | Результат |
| --- | --- |
| `.venv/Scripts/python.exe -m ruff check .` | exit 0, All checks passed |
| `-m ruff format --check .` | exit 0, 27 файлов отформатированы |
| `-m pytest` (финальный набор через check.ps1 -PythonOnly) | exit 0, **198 passed**, включая все прежние 78 MVP-01 и 120 новых проверок; имитации не считаются аппаратными испытаниями |
| `scripts/check.ps1 -JdkPath <JBR21> -SdkPath <existing SDK>` | exit 0: на том шаге 189 Python-тестов, wheel, полная неизменённая Android-регрессия; BUILD SUCCESSFUL 1m10s, 50 задач выполнены |
| Kotlin/JVM XML после полной регрессии | **74 tests, 0 failures, 0 errors, 0 skipped** |
| Android lint / assembleDebug | 0 ошибок, прежние 5 предупреждений MVP-01; debug APK собран без установки на телефон |
| `scripts/check.ps1 -PythonOnly` после доработки защиты ADB-сервера | exit 0: **198 тестов**, Ruff/format, wheel, diff check; Android в этом отдельном прогоне NOT_RUN (уже пройден выше; Android-файлы не менялись) |
| `-m pip install --no-deps --force-reinstall dist/android_inspection_r1-0.1.0-py3-none-any.whl` | exit 0; установлен финальный wheel только в `.venv` |
| `-m pip check` | exit 0, No broken requirements found |
| CLI вне каталогов исходников, из `.cache` | пакеты из `.venv/Lib/site-packages`; новый scan --serial ... --json exit 0, JSON прошёл parse_device_snapshot; читаемый UTF-8 scan exit 0 |
| Прежняя команда `-m desktop_bench packages/contracts/fixtures/measured.synthetic.json` | exit 0, VALID_CONTRACT (not a device test), сохранена и из установленного wheel |
| Сравнение исходного models.py, USB message.schema.json и Kotlin Contracts.kt с index | совпадают (с учётом LF/CRLF), протокол 1.0.0 сохранён |
| Финальный `git diff --check`, Ruff/format, аудит wheel/evidence | exit 0; в новых/отслеживаемых текстах нет serial подключённого телефона или заголовка приватного ключа; все snapshot evidence проходят контракт; wheel содержит новые модули/схему и не содержит test fakes |

Покрыты пустой список, unauthorized/offline/неизвестное состояние, несколько устройств,
выбор нужного transport, отсутствие/смена выбранного, ошибки и ограничение вывода,
deadline, безопасные ошибки без сырого stderr, отсутствие сохранения, неизвестные
данные/единицы/даты, подменённая разработчиком батарея (updates stopped), UTF-8 pipes,
неисполнение shell-инъекций, локальные серверы с неверным протоколом, PnP и schema drift.

Найденное при реализации и исправления: Android df /data может сообщать bind mount
/data/user/0; добавлен разрешённый формат и отдельный тест. Windows ANSI pipe мог
сломать кириллицу/знак ×; вывод CLI явно UTF-8 с тестом через ASCII pipe. Проверка
version учитывает Windows CRLF. Ошибка синтаксиса PnP-скрипта исправлена и покрыта
реальным PowerShell grammar test без опроса устройств. Первые pytest IDs для
огромной byte-строки давали ошибку Windows path — заменены короткими IDs; тесты не
ослаблялись и функциональные проверки остались.

### Физическое устройство и evidence

- Телефон: **Google Pixel 8 / shiba**, Android **16**, API **36**, прошивка **CP1A.260505.005**, патч **2026-05-05**, SoC **Tensor G3 / zuma**, ABI **arm64-v8a**.
- ADB: существующий SDK Platform Tools **35.0.2-12147458**, protocol 1.0.41, локальный сервер 5037. Второй существующий ADB из Downloads не изменялся.
- Скан получил RAM **7 940 775 936 bytes**, /data **117 742 587 904 bytes**, physical display **1080×2400**. Свободное место и батарея — показания на момент каждого JSON, не постоянная характеристика. На первом исправленном скане: /data available **7 539 089 408 bytes**, заряд **100%**, температура **26.3°C**, напряжение **4350 mV**. Не оценка здоровья батареи.
- `adb scan`: exit 0, **PARTIAL** — **18 AVAILABLE из 19**, screen_override = null / UNKNOWN / not_available. После повторного подтверждения RSA установленный wheel получил тот же набор характеристик; plain output и JSON валидны.
- При USB disconnect во время реального чтения: **INTERRUPTED / disconnected**, подтверждённые поля сохранены, неподтверждённые null. Это настоящий разрыв, не fake.
- При отключённом телефоне CLI devices сообщил **NO_DEVICES**, scan отказал до чтения. В отдельный момент Windows PnP видел **Pixel 8 / WPD, VID=18D1, PID=4EE1, code=0**, ADB ещё не видел устройство. Такой результат не выдан за ADB-разрешение.
- После штатного отзыва владельцем USB-доверия: реальный список **unauthorized**; CLI scan --json вернул **exit 2 / DEVICE_UNAUTHORIZED**. Владелец подтвердил RSA; повторно проверен **device**, скан **exit 0**. Bench не менял настройки защиты.
- Evidence: [перечень](evidence/mvp-03/README.md), `pixel8-scan.json`, `pixel8-usb-interrupted.json`, `pixel8-unauthorized.json`, `pixel8-recovered-scan.json`. Только обезличенные технические данные, без serial и сырых dumps.

### Артефакты проверенной реализации

| Файл | Размер bytes | SHA-256 |
| --- | --- | --- |
| `dist/android_inspection_r1-0.1.0-py3-none-any.whl` | 27656 | `c24dbc7d9e9e02ce9176263b72432a7448525d50938fb5df4bbf442b8cd328a7` |
| `apps/android-diagnostics/app/build/outputs/apk/debug/app-debug.apk` | 1109284 | `5617818b99a711648b34f3a020bd026cc09dd46c9b303d043f235bf1a927b67d` |
| `packages/contracts/src/inspection_contracts/v1/device-snapshot.schema.json` | 48393 | `41433aa75d0fa9c0f82350a861fe33e73560a8c5827398da0831442492795104` |

Сборки/окружения игнорируются Git; хеши идентифицируют проверенные файлы, не обещают
побайтовое совпадение будущих ZIP-сборок. Новых зависимостей/драйверов не установлено.

### Что осталось и следующий шаг R1

- **NOT_RUN, обязательный критерий**: два физических Android, обязательный выбор,
  адресация команд первому/второму и отсутствие переключения на второй при потере
  первого. Unit-тесты это проверяют, но не закрывают физическую приёмку. До неё REVIEW.
- Реальный offline, неисправный драйвер/кабель, второй Windows-ПК и другие OEM
  не испытывались. Корректная обработка этих ошибок проверена автоматикой;
  универсальная аппаратная совместимость не заявлена.
- APK install/start, USB bridge/token/roundtrip/cleanup и расширенная диагностика
  не реализованы/не запускались: это MVP-04 и последующие задачи. Сервер, PostgreSQL,
  React, рабочая авторизация, цены и сбор внешних данных не начинались.
- Команды пользователю и шаги повторной приёмки — README, раздел MVP-03.
  Следующий шаг: получить второй тестовый телефон и завершить приёмку MVP-03;
  MVP-04 не начинать без отдельного подтверждения Ильгара. active_stage=R1,
  next_stage_approval=NOT_GRANTED, last_verified_commit=NONE сохранены.

## Шаблон записи
- Дата, этап, ID, исполнитель:
- Изменённые файлы / контракт:
- Команды и фактический результат (exit code / краткий вывод):
- Аппаратная проверка: модель, Android, версия сборки, обезличенный результат:
- Что не проверено / почему:
- Статус задачи и открытые блокеры:
- Commit SHA (после разрешения) / ссылки на evidence:
- Следующее действие текущего этапа:
