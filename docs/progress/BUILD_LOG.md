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

## 2026-12-07 — закрытие MVP-03 по подтверждению Ильгара

- Источник физического доказательства: сообщение Ильгара в этом чате: «Со вторым физическим Android-устройством я сам проверил, все ок. Отметь MVP-03 как DONE».
- MVP-03 переведён REVIEW → **DONE** по явному подтверждению владельца о самостоятельной проверке ранее открытого критерия со вторым Android. Codex повторно этот физический сценарий не выполнял. Модель/версия второго устройства, отдельные команды, raw logs и время испытания владельцем не предоставлены; не выдумывались. Универсальная совместимость и реальные offline/driver-error сценарии этим не заявлены.
- Историческая запись MVP-03 выше сохраняет состояние на момент выполнения. Ранее полученные 198 Python / 74 Kotlin checks и обезличенный Pixel 8 evidence не заменены новым фиктивным прогоном.
- На preflight следующей задачи: HEAD `df6f8cc` (`feat: implement MVP-03 USB and ADB integration`), main ahead 1, рабочее дерево чистое до этой правки. Коммит уже существовал до текущего запуска; Codex не выполнял commit/push/tag.
- Ильгар разрешил MVP-04 в R1 с отдельным условием: сначала подробный технический план, код только после подтверждения. В текущем запуске прочитаны правила/требования и рабочие Python/Kotlin-компоненты. Python 3.13.14, JBR 21.0.4, SDK ADB 35.0.2 доступны; read-only список ADB содержит одно устройство в состоянии device. APK не устанавливался/не запускался/не удалялся, reverse/listener/сессия не создавались; сборки и новые тесты не запускались.
- Изменения сейчас только документационные: CURRENT_STAGE, этот журнал, текущий статус в README и evidence index. active_stage=R1, stage_status=IN_PROGRESS, next_stage_approval=NOT_GRANTED сохранены; MVP-04 остаётся TODO до подтверждения плана.

## 2026-12-07 — R1 — MVP-04

- Исполнитель: Codex; подробный технический план подтверждён Ильгаром в чате.
  Разрешены только MVP-04/R1 и тестовый Pixel. Перед физическим запуском Ильгар
  подтвердил готовность телефона; кнопки согласия/Стоп, отключение кабеля и RSA
  выполнял сам владелец. Root/обход разрешений/личные данные не использовались.
- Базовый HEAD `df6f8cc`; предыдущие документационные правки закрытия MVP-03
  сохранены. **Commit/push/tag не выполнялись**, last_verified_commit=NONE.
- Итог: **MVP-04 DONE**: собственный APK 0.2.0, реальные параметры Android API через
  протокол 1.1.0 и ADB reverse, повторы/отмена/USB loss/cleanup подтверждены на Pixel.
  R1 остаётся IN_PROGRESS, MVP-02 TODO, R2/R3/R4 закрыты.

### Файлы и реализованный цикл

- `desktop_bench/android_bridge/{apk,wire,session,cli}.py`, `__init__.py`, публичный
  `signer.sha256`: APK inspection/signature pin, операции только своего пакета,
  length-framed socket, HMAC bootstrap, временная сессия, receipt и адресный cleanup.
- `desktop_bench/cli.py`: dispatch apk inspect/run/cleanup. Старые JSON validator и
  adb doctor/devices/scan сохранены. `adb/process.py`: дополнительный ограниченный
  stdin (до 4096 bytes) для приватного bootstrap; прежние defaults/лимиты сохранены.
- Kotlin `BridgeContracts.kt`, `BridgeClient.kt`, `BatteryReader.kt`, дополнения
  MainActivity, manifest INTERNET и версия 0.2.0/code 2. Существующий модуль app,
  minSdk26/compile-target35, без новых модулей/библиотек/служб. `Contracts.checkKeys`
  изменён private → internal для переиспользования строгой проверки JSON; поведение
  v1.0 не менялось, прежние тесты сохранены.
- `inspection_contracts/bridge.py`, ресурс `v1_1/message.schema.json`, общие
  `bridge-cases.json` и `bridge-auth.synthetic.json`, Python/Kotlin tests.
  v1.0 и DeviceSnapshot 1.0 независимы и сохраняют совместимость.
- `pyproject.toml` и `scripts/export-schema.py`: упаковка новых модулей, pin/schema и
  экспорт новой схемы. README, contracts README, DEPENDENCIES, CURRENT_STAGE и
  `docs/progress/evidence/mvp-04/` обновлены.

Цикл: выбранный авторизованный transport → локальный APK signature/package/minSdk
preflight → проверка уже установленного собственного пакета → явное согласие
оператора → install → reverse --no-rebind → bootstrap через stdin/run-as своего
debuggable пакета → видимый Activity → HMAC handshake → согласие на телефоне →
TEST_START battery.basic → семь TEST_RESULT → ACK/SESSION_COMPLETE → закрытие
сокетов → удаление собственного reverse/package → проверка отсутствия.

Listener только 127.0.0.1, без центрального API. Токен 32 bytes, TTL 60 s,
одноразовый; не попадает в am extras/argv/логи/отчёт. HMAC с разделением client/server
и nonce проверяет обе стороны; это аутентификация, не шифрование показаний. Локальный
bootstrap-файл читается и удаляется APK. Heartbeat 2 s / timeout 8 s, consent 60 s,
APK lifetime до 120 s. Новая сессия требует нового UUID/token, автоматического
resume/switch на другой аппарат нет. Вывод/JSON ограничен 65 536 bytes на frame.

Результаты содержат только батарею, technical provenance, session/message/attempt,
source/version/API/time/evidence; неизвестное null/UNKNOWN, без ADB fallback и PASS.
При ошибке очистка вызывается в finally; PENDING сохраняется честно. Receipt с
локальным serial/пакетом/сертификатом/mapping находится вне Git, без токена и
измерений. Чужой сертификат/пакет/mapping не удаляется. После восстановления USB
очистка выполняется отдельно, без повторного измерения.

### Автоматические и регрессионные проверки

| Команда / сценарий | Факт |
| --- | --- |
| `.venv/Scripts/python.exe -m ruff check .` / `-m ruff format --check .` | exit 0; финально 39 Python-файлов отформатированы |
| `.\scripts\check.ps1 -PythonOnly` | exit 0; **264 passed**, wheel собран, diff check; Android в этом отдельном прогоне NOT_RUN, проверен отдельной командой ниже |
| `gradlew.bat -p apps/android-diagnostics --no-daemon --console=plain testDebugUnitTest lintDebug assembleDebug` с JBR21/SDK | exit 0, финальный BUILD SUCCESSFUL 54s |
| Kotlin/JVM XML | **107 tests / 0 failures / 0 errors / 0 skipped**: прежние 74 + 31 общих bridge-case + 2 Battery/HMAC tests |
| Android lint | **0 ошибок / 6 предупреждений**: AGP version ×3, DataExtractionRules, MissingApplicationIcon, UnusedResources (старый skeleton_notice) |
| `pip install --no-deps --force-reinstall dist/android_inspection_r1-0.1.0-py3-none-any.whl` | exit 0, только проектная .venv; новых зависимостей нет |
| `pip check` | exit 0, No broken requirements found |
| Установленный wheel из `.cache`, вне исходников: apk inspect | exit 0, итоговый APK/certificate/API36 проверены; после cleanup installed=false |
| Установленный wheel: прежняя JSON validation и adb devices | exit 0, старый функционал работает; serial в выводе замаскирован |
| Установленный wheel: apk run --owner-consent --json | реальный Pixel, **exit 0 / COMPLETE / cleanup COMPLETE**, финальный артефакт |
| Финальный Ruff/format, git diff --check и аудит артефактов/evidence | exit 0; код wheel совпадает с исходниками, v1.0/DeviceSnapshot сохранены, fixtures не включены в wheel, в Git-кандидатах/evidence нет serial подключённого телефона, реального токена/handshake proofs или приватного ключа |
| Независимая финальная проверка устройства | собственного пакета нет, reverse mappings пусты, cleanup receipt/lock отсутствуют |

Тесты охватывают framing/fragmentation/лимит/UTF-8, strict JSON и версионирование,
согласованные Python/Kotlin DTO и HMAC vectors, чужую сессию/истёкший/повторный секрет,
seq/dedup/ACK/retry, heartbeat timeout, consent gate, подпись/пакет/minSdk, ошибки
install/reverse/bootstrap/start, disconnect, поддельный receipt, незавершённый
cleanup и recovery. Интеграционный тест использует реальные локальные сокеты с
синтетическим APK-peer; он не выдаётся за физическое испытание. Старые 198 тестов
MVP-01/03 входят в общий набор. Ошибка PackageManager «пакет отсутствует» (exit 1 и
пустые stdout/stderr) обработана отдельно; minSdkVersion SDK35 и Windows CRLF
учтены при разборе SDK output.

### Физическая приёмка — Pixel 8, Android 16 / API 36

ADB SDK 35.0.2; пакет `org.androidinspection.diagnostics`; Kotlin app 0.2.0.

| Проверка | Реальный результат / evidence |
| --- | --- |
| Первый install/start/consent/Android API/roundtrip/uninstall | COMPLETE, 7 MEASURED, cleanup COMPLETE; pixel8-roundtrip-1.json |
| Повторный запуск | COMPLETE, новые session/sample IDs, cleanup COMPLETE; pixel8-roundtrip-2.json |
| «Стоп» до измерения | ERROR / CONSENT_DENIED, 0 результатов, cleanup COMPLETE; pixel8-cancel.json |
| USB loss при открытом APK до согласия | INTERRUPTED / DEVICE_NOT_FOUND, cleanup PENDING; pixel8-usb-loss.json |
| Android после USB loss | Ильгар подтвердил текст о потере связи/отклонённом подключении; APK не продолжил измерение |
| Подключение/RSA и cleanup receipt | COMPLETE; пакет отсутствует, reverse=0, receipt=0, lock=0; pixel8-usb-recovery-cleanup.json |
| Финальный wheel + финальный APK | CLI exit 0, COMPLETE, 7 Android API readings, cleanup COMPLETE; pixel8-final-installed-cli.json |

Финальные показания: заряд **100%**, температура **32.8°C**, напряжение **4341 mV**,
charging_state **not_charging**, power_source **usb**, present **true**, technology
**Li-ion**. Это значения в момент запроса, не оценка исправности/SOH. Разные сборки
в ходе разработки идентифицированы apk_sha256 в каждом report; финальный
положительный тест выполнен именно итоговым установленным wheel и итоговым APK.

Evidence — [перечень](evidence/mvp-04/README.md), только обезличенные JSON, без
serial, bootstrap, handshake proofs или cleanup receipts. Частные файлы очистки
после восстановления удалены. Новых действий на телефоне после финального цикла
не требуется; APK удалён, USB-отладку/доверие владелец может штатно выключить.

### Итоговые локальные артефакты

| Файл | Размер bytes | SHA-256 |
| --- | --- | --- |
| `dist/android_inspection_r1-0.1.0-py3-none-any.whl` | 43681 | `0cc4947089acb051f23d576211080d8e5728045e66c03d157e3f49f0e26273ac` |
| `apps/android-diagnostics/app/build/outputs/apk/debug/app-debug.apk` | 1194174 | `45f553fafa0bf603de88c4ede92e8d7916aea5c3ba5700ae7f76b686ca783b3b` |
| `packages/contracts/src/inspection_contracts/v1_1/message.schema.json` | 11170 | `d6a0a98585ae515ba9f92f8aac752bad3685d12be8daad17450c5e4eb4dc9b26` |

### Ограничения / следующий шаг

- Debug APK/run-as bootstrap, закреплённый существующий сертификат: не release-
  дистрибутив и не согласованный ключ поставки. Ключ не находится в Git. При
  несовпадении подписи — отказ, без ослабления проверки.
- Реальная проверка MVP-04 выполнена на одном Pixel. Другие OEM/версии Android,
  второй Windows-ПК и одновременный APK-канал двух телефонов не испытывались;
  адресация/изоляция дополнительно покрыты автоматикой и MVP-03, универсальная
  совместимость не заявлена. Ошибки установки/подписи/разрешений воспроизводились
  в тестах, защита телефона для этого не менялась.
- Нагрузка, камеры, тач и остальные задачи R2 отсутствуют. Сервер, БД, React,
  полный Windows UI, производственная авторизация и сбор цен не начинались.
- MVP-02 остаётся TODO. R1 не закрывается автоматически; далее только отдельный
  выбор исследования MVP-02/подготовки показа в R1. Допуска R2 нет.

## 2026-12-08 — R1 — MVP-02

- Ильгар подтвердил план и практическое исследование в этом чате. Итоговое
  указание географии: все доступные города России, общая сводка с сохранением
  региона предложения. R1 остаётся активным, допуска R2 нет.
- Preflight: HEAD `9c00ba7`, `main` ahead 2, рабочее дерево чистое. Прочитаны
  AGENTS, CURRENT_STAGE, PLANS, R1, scope/backlog/acceptance и тематические документы
  каталога/цен/PoC. Ценовых адаптеров ранее не было. Python 3.13.14, проектные
  pytest/Ruff/Pydantic доступны; новых зависимостей и глобальных установок нет.
- **Итог MVP-02: BLOCKED**, не DONE. Доказанного бесплатного разрешённого канала
  актуальных цен не найдено в ограниченном исследовании. Рыночные предложения
  не собраны; полнота выборки, цены, медианы, precision и покрытие не измерены.
  Это не доказательство отсутствия всех возможных источников на рынке.

### Изменения и реальные доказательства

- Добавлен изолированный `research/market_sources`: HTTP-аудит политик, CLI,
  контракт market-offer/1 и JSON Schema, Decimal, чистая нормализация, объяснимые
  фильтры, сегменты состояния/продавца, дедупликация и IQR при n >= 10. Диагностическое
  ядро, ADB, Kotlin APK и контракты USB v1/v1.1 не изменены. Исследование не входит
  в wheel. Существующий pytest конфиг включает исследовательские тесты.
- Реальный аудитор проверил 11 кандидатов: семь из запроса, Легенду, Пионер,
  airoom, дополнительно найденный Центр Связи. 14 фактических HTTP-запросов:
  7 прочитанных ответов, 6 сетевых ошибок, 1 ограничение размера; URL условий
  Авито пропущен до запроса из-за непроверенного robots. Все отдельные исходы
  сохранены в [audit.json](../research/mvp-02/runs/2026-12-08-01/audit.json).
  Время 07.12 23:44:57–23:46:01 UTC = 08.12 02:44:57–02:46:01 МСК.
- Получены и сохранены robots Авроры, Goodcom, Komissionki, Легенды, Пионера,
  airoom (правила и хеши, без полных HTML). Аврора/airoom запрещают GPTBot;
  Komissionki закрывает API, поиск, query URL и `/product/*`. Нельзя менять
  идентичность или использовать другой хост для преодоления запрета.
- Юла, пункт 11, и Goodcom, пункт 9.4: требуется специальное согласование.
  Эти публичные условия прочитаны веб-инструментом; прямое чтение Goodcom
  отдельно завершилось timeout после HTTP 200. Не выдано за успешную загрузку.
  У Легенды реально прочитана страница документов, но лицензии данных/фида нет;
  соглашение Пионера превысило лимит прямого чтения, просмотрено веб-инструментом.
- GitHub API: три реальных HTTP 200. TechBot и avito-parser: license null,
  не интерпретируется как свободная лицензия. Avito RU Scraper: MIT для
  документации, сборщик размещён в платном Apify и использует residential proxy;
  исключён. Код репозиториев не копировался/не запускался. Метаданные сохранены
  в [repositories.json](../research/mvp-02/runs/2026-12-08-01/repositories.json).
- Подготовлены 50 поисковых конфигураций и 15 пилотных, включая Pixel 8 128 ГБ
  и все запрошенные бренды. Это не каталог и не 50 полученных выборок. JSON/CSV
  хранят null/пустую ячейку вместо неизмеренных цен и количества предложений.
- Живые адаптеры не подключены из-за отсутствия допуска. `collect --source avrora`
  проверен отдельным процессом: **exit 2, BLOCKED/SOURCE_NOT_ENABLED**, без сети.
  При ручном ENABLED без проверенного адаптера — UNSUPPORTED, не пустой успех.
- Подготовлены [отчёт](../research/mvp-02/REPORT.md), реестр, web-review,
  [инструкция](../research/mvp-02/README.md), рекомендации R3 и черновик запроса
  разрешения владельцу каталога. Обращения никому не отправлялись.

### Проверки

| Проверка | Фактический результат |
| --- | --- |
| Первый исследовательский pytest | 64 passed; затем добавлены проверки пограничных сценариев |
| Полный `scripts/check.ps1` с JBR21/SDK35 | exit 0: на этом прогоне 328 Python, wheel, diff check; clean Android build SUCCESSFUL за 1m09s |
| Kotlin/JVM XML после clean | 107 tests, 0 failures/errors/skipped |
| Android lint | 0 Error/Fatal, 6 прежних Warning; APK собран, на телефон не установлен |
| Итоговый pytest после дополнений | 338 passed: все прежние 264 и 74 исследовательских теста |
| Ruff check / format | Пройдены; существующее приложение не переписано |
| Wheel inspection | Исследовательский код/данные не включены, зависимости диагностики сохранены |
| Финальный build / pip check / git diff --check | exit 0 для каждого; wheel повторно собран после последних правок исследования |
| Реальная коллекция цен / 200 размеченных предложений / 7 дней | NOT_RUN: нет допущенного источника, синтетика не использована как evidence |

Машинная сводка итогового прогона:
[checks.json](../research/mvp-02/runs/2026-12-08-01/checks.json). JUnit XML Python
хранится локально в `.cache/mvp-02/final-pytest.xml`; наружу вынесены только счётчики.
Проверены JSON/CSV, 50 строк с null-метриками, локальные ссылки и отсутствие правок
`apps/` / `packages/`. Новых аппаратных тестов и установки APK не было.

Во время разработки исправлены форматирование и тестовый double без атрибута
delay (один промежуточный тест упал, исправлен; итоговый набор прошёл). Добавлены
тесты конфликтов модели/памяти, платы за месяц/цены от, состояний, дедупликации,
null/Decimal, будущего timestamp, редиректов, 401/403/429, challenge, размера,
непроверенного/запрещающего robots и чрезмерного Crawl-delay. Сетевые тесты только
с синтетическим транспортом; реальный HTTP-аудит хранится отдельно.

### MVP-03 и ограничения следующего шага

- MVP-03 остаётся DONE по прежнему Pixel evidence и сообщению Ильгара о втором
  телефоне. Отдельных новых логов второго аппарата нет; Codex не приписывает себе
  повторное испытание. Исторический NOT_RUN в старой таблице не отменяет позднее
  подтверждение владельца. Реальные offline/ошибка драйвера, второй Windows-ПК
  и широкая OEM-совместимость остаются NOT_RUN. Новых действий на телефоне не было.
- M09/MVP-13/MA-09 остаются BLOCKED. Следующий шаг в R1 — получить документированный
  бесплатный допуск/фид хотя бы одного источника и выполнить малую реальную выборку.
  Семь дней и качество рынка не закрываются одним запуском или unit-тестами.
- CURRENT_STAGE, этот журнал, README и документация исследования обновлены.
  Исправлена устаревшая запись CURRENT_STAGE про незакоммиченный MVP-04: commit
  `9c00ba7` уже существовал на входе. В текущей задаче commit/push/tag не выполнялись.
  R1 не закрыт, R2 не открыт; сервер/БД/React/worker не создавались.

## 2026-12-08 — документация v1.4 и активация R2

- Основание: явное подтверждение Ильгара в чате v1.4, нового порядка/архитектуры
  и R2-ARCH-01/CORE-01. Разрешён R2 без отдельного контрольного созвона R1.
  Общая демонстрация R1 + R2; согласования с Денисом ещё не было, R1 не принят.
- Preflight: HEAD 5dd79c3, main синхронизирован с origin/main, дерево было чистое.
  Текущая задача разрешает **только Markdown**, без изменения кода/установок/железа.
- CURRENT_STAGE: active_stage=R2, entry approval Ильгара отдельно от customer
  acceptance; MVP-01/03/04 DONE сохранены, MVP-02 BLOCKED, R3/R4 LOCKED,
  next_stage_approval=NOT_GRANTED относится к R3. task_in_progress=NONE,
  next_task=R2-ARCH-01, пока план; программная реализация не начата.
- Синхронизированы AGENTS/PLANS/README/START_HERE/PROMPTS/CHANGELOG, scope/рубежи/
  backlog/приёмка/коммуникация, этапы R1–R4 и тематические документы. Обновлены
  вводные 32 документов, добавлены ADR-012 и кандидат ADR-013. Исторический
  ADR-011/CHANGELOG/старые записи журнала сохранены. Полный функциональный объём
  ТЗ, исходные ID, все 19 иллюстраций и фактическое evidence не переписаны.
- Новые задачи: R2-ARCH-01, R2-CORE-01, R2-UI-01, R2-UI-02, R2-PRICE-01,
  R2-DEMO-01. R2-UI — переиспользуемый стиль конечного продукта, а не одноразовые
  экраны; после значимых UI-задач нужна точная проверенная команда быстрого запуска.
  Сейчас GUI отсутствует; будущая команда не выдаётся за работающую.
- MVP-02/R2-PRICE-01 идут с начала R2 параллельно диагностике. Pixel 8 128 ГБ →
  несколько моделей → исходный широкий охват. Ручной импорт реальных предложений
  разрешён как резерв, не автоисточник. Настройки коэффициентов/уценок без кода,
  TEST/DRAFT отдельно от APPROVED; реальные значения ещё не согласованы.
- CPU/RAM обязательны; невалидация = BLOCKED/запуск отключён, не отмена требования.
  GPU/I/O исследуются, невыполненная часть сохраняется в полном backlog.
- Добавлены подробный план R2-ARCH-01 и черновик общего протокола R1_R2_REVIEW
  (PENDING/NOT_HELD). ContentProvider не принят окончательно: сначала signed release
  на Pixel debuggable=false без run-as, отдельный обычный probe UID, TTL/anti-replay,
  выбранный телефон, согласие, секреты и отмена/USB loss/cleanup. При неуспехе
  исследовать штатную альтернативу и записать ADR.
- Все новые программные/физические сценарии NOT_RUN. Прежние 338 Python/107 Kotlin
  и Pixel evidence относятся к прошлым задачам, не повторялись и не доказывают R2.
  В этой задаче нет установки APK/зависимостей, сетевого сбора, нагрузки или сервера.
- Проверены 65 Markdown, 335 локальных ссылок/изображений и anchors: 0 ошибок;
  UTF-8/управляющие символы/code fences корректны. Сохранены все 47 разделов ТЗ
  (46 функциональных без изменений, раздел 43 — новый порядок), 19 иллюстраций,
  исходные MVP/MA ID, прежние DONE/журнал/CHANGELOG/ADR и JSON/CSV evidence.
  6 новых задач, граф зависимостей ацикличен, действующих конфликтов прежнего
  порядка не найдено. Только 59 существующих + 2 новых .md; git diff --check exit 0.
  Итоги — docs/41_DOCUMENTATION_AUDIT.md. Проверяющий анализатор работал в памяти,
  программный скрипт в репозиторий не добавлялся.
- Следующий шаг — отдельная реализация малого эксперимента R2-ARCH-01 по его плану;
  текущий документационный пакет не запускает код. Commit/push/tag не выполнялись.

## 2026-12-08–09 — R2 — R2-ARCH-01, release-bootstrap (REVIEW)

- Разрешение: Ильгар подтвердил v1.4/план и реализацию только ARCH; отдельно разрешил
  установить/удалить release/probe на подключённом Redmi вместо недоступного Pixel.
  R1 не принят, MVP-02 BLOCKED; CORE/UI/расширенная диагностика/сервер/БД не начаты.
- Созданы отдельные Gradle-модули release-experiment и bootstrap-probe/locks.
  Release applicationId отличается от debug, debuggable=false. Ранее рабочий debug
  не удалялся/не мигрировался. BridgeClient получил optional memory bootstrap source,
  прежний file bootstrap default сохранён; BatteryReader/USB 1.0/1.1 не переписаны.
- Python: Artifact/PackageOps получили явную pinned policy и signed-provider ветку,
  адресные release receipts/cleanup без run-as, CLI apk-release. PKCS12 DEVELOPMENT
  identity вне Git с owner-only ACL; JDK helper подписывает stdin, не аргументы.
  Сертификат проверяется до установки и независимо на извлечённом установленном APK
  перед удалением. .p12/.pfx добавлены в ignore. Production ключ не создан/не согласован.
- Узкий ContentProvider: реальный Binder shell UID + RSA challenge binding (UID сам
  по себе недостаточен), bounded length-prefixed pipe, monotonic TTL ≤60s, одноразовые
  pending/active состояния, строгие поля, обязательный HMAC handshake и согласие.
  Начальный EOF-зависимый/короткий эксперимент не подтвердил valid pending; framing
  исправлен, итоговые реальные bootstrap negatives 14/14. Ограничения/ключевые роли
  development vs production и отсутствие forensic RAM-гарантий — в ADR-013.
- Автоматика: исходные 338 Python PASS; итог **373 PASS**, Ruff check/format exit 0,
  wheel build/pip check exit 0. Wheel установлен только в проектную .venv --no-deps;
  файлы wheel/installed побайтно сверены с актуальными исходниками. Kotlin/JVM:
  debug 107 + release 11 = **118 PASS**. Общие security fixtures synthetic, не измерения.
  build-release.ps1: debug/release/probe собраны, lint 0 errors, warnings 6/3/3.
- Реальное железо: Redmi M2101K6G Android 13/API33. Три COMPLETE по семь battery API
  показаний, новые session/sample, cleanup COMPLETE; третий на итоговом APK SHA-256
  6e000f3dfb0982fe2a4575e5c08304f4d65d430501bc29ba067dba60eeee4274.
  Проверены обычный чужой UID/другой signer, unsigned shell, TTL, подмена session,
  pending/старый challenge/завершённая сессия replay, собственные argv/outputs/PID-log.
  Реальный Stop → CONSENT_DENIED; Домой → INTERRUPTED/CONNECTION_LOST; без согласия
  PHASE_TIMEOUT. В отрицательных сценариях 0 результатов, APK удалён.
- USB loss: оператор отключил кабель после AUTHENTICATED, подтвердил сообщение о
  потере связи; INTERRUPTED/0 результатов/cleanup PENDING. Возврат того же аппарата:
  только cleanup с повторной проверкой identity/certificate, exit 0 COMPLETE;
  скан не возобновлялся. Итоговый снимок: оба тестовых APK отсутствуют, reverse и
  normal/experiment receipts/device locks =0. Защита телефона/Windows не отключалась.
- Штатные установки иногда давали INSTALL_FAILED_USER_RESTRICTED: часть prompt
  оператор пропустил, позже сообщал об отсутствии окна; точная причина ограничения
  не установлена. После предложенных владельцем переподключений штатно продолжены.
  Один запуск из-за противоречивой подсказки исследовательского CLI дал измерения:
  сохранён как положительный, не как USB loss. Добавлены явные negative scenarios
  и запрет TEST_START при случайном согласии; USB loss проверен отдельным запуском.
- Evidence/матрица: [отчёт](evidence/r2-arch-01/REPORT.md), только обезличенные данные.
  README содержит сборку, CLI, отдельные hardware scripts и recovery команды;
  CURRENT_STAGE/план/ADR/зависимости обновлены, история R1/v1.4 сохранена.
- Статус **REVIEW**, не DONE: обязательный Pixel 8 Android 16 недоступен по ответу
  владельца, его полная matrix NOT_RUN. Два физических аппарата одновременно,
  второй Windows/OEM-парк отдельно NOT_RUN. Следующий шаг только ARCH на Pixel.
  Commit/push/tag не выполнялись; R2-CORE-01 не разрешён.
- Финальный аудит: 67 Markdown / 355 локальных ссылок и anchors без ошибок,
  evidence JSON валидны, git diff --check exit 0. Signing password matches в своих
  изменениях и просмотренных текстовых build/cache-артефактах =0. Зафиксирован
  нулевой остаток APK/reverse/receipts/locks после USB recovery.

## 2026-12-09 — перенос Pixel-приёмки ARCH и план R2-CORE-01

- Явное решение Ильгара: R2-ARCH-01 остаётся **REVIEW**, обязательные физические
  проверки Pixel 8 Android 16 перенесены на позже, **до общей демонстрации R1 + R2**.
  Они NOT_RUN, не отменены и не заменены Redmi. R1 не принят, MVP-02 BLOCKED.
- Разрешён переход к R2-CORE-01 на основании физически проверенной Redmi release-
  архитектуры, без ожидания Pixel. Сейчас только технический план; программный
  код требует его подтверждения. UI/Compose/MVP-05–09/сервер/БД/R3/R4 не разрешены.
- Read-only preflight: чистый Git, HEAD 8aaf480 (предыдущий ARCH уже сохранён
  владельцем), Python 3.13.14, ADB 35.0.2, подключён Redmi M2101K6G. Прочитаны
  правила/план/активный этап, ADR-013, журнал, contracts v1.0/v1.1, release bootstrap,
  session/wire, Kotlin BridgeClient/Activity/BatteryReader. Собственного CORE-файла
  ещё не было; исходное определение — stage/backlog. Прочитаны Android API/lifecycle
  первоисточники для предлагаемого поведения, библиотек/зависимостей не добавляли.
- Подготовлен [подробный план](../stages/R2_CORE_01.md): независимые контроллеры,
  v1.2 без downgrade/ломки v1.1, реестр, typed events/results, корреляция попыток,
  bounded history/queues, отдельные deadlines, lifecycle/permission ports,
  battery.basic + безопасный memory.basic и явный manual mode, Redmi/Pixel критерии.
  План **PLAN_PENDING_APPROVAL / CODE_NOT_STARTED**, не реализованный функционал.
- CURRENT_STAGE/PLANS/AGENTS и связанные stage/ADR/backlog/review/README синхронизируют
  явное исключение шлюза ARCH → CORE. Исторический ARCH evidence не переписан,
  DONE не выставлялся. Тесты/сборки/APK-установки/измерения в этом планировании
  не запускались: прежние 373 Python/118 JVM относятся к ARCH, не доказывают CORE.
- Проверка документации: 68 Markdown / 364 локальных ссылок и anchors, 0 ошибок;
  git diff --check exit 0. Изменены только 11 Markdown (10 существующих + новый план),
  программных изменений нет. Commit/push/tag не выполнялись.
  Следующий шаг — подтверждение плана CORE, затем только его реализация.

## 2026-12-09 — R2-CORE-01, реализация и физическая матрица (IN_PROGRESS)

- Ильгар полностью подтвердил CORE-план, USB1.2/core APK0.3.0 и Redmi-испытания.
  ARCH остаётся REVIEW: Pixel 8 Android16 отложен до общего показа. UI/Compose,
  расширенные модули, сервер/БД и R3/R4 не начинались. Commit/push/tag не выполнялись.
- Добавлены отдельные strict contracts/schemas v1.2 и общие Python/Kotlin fixtures;
  прежние v1.0/v1.1 сохранены. Реестр, независимые контроллеры, очередь и immutable
  attempts, три режима, typed progress/prompts/results, раздельные cumulative
  monotonic budgets, limits, lifecycle/permission ports, действительная отмена worker.
  Реальные passive battery/basic и memory/basic, operator.reported отдельно от API.
- Подписанный core flavor0.3.0 debuggable=false без run-as, прежние debug/legacy
  сохранены. Python SessionOwner за nonblocking controller API владеет loopback,
  selected-device guard, bootstrap, reverse и cleanup. Старый strict cleanup receipt
  переиспользован; подпись установленного APK проверяется перед удалением.
- Полная Python-регрессия: 446 passed, Ruff check/format успешны; wheel собран и
  переустановлен --no-deps только в .venv, pip check успешен. Новые real-socket tests
  не выдаются за аппаратные данные. Gradle debug/legacy/core/probe сборки/lint:
  BUILD SUCCESSFUL; JVM173 (107+11+55), lint0 errors, warnings6/3/11/3.
- Начальная core-сборка c7dc…: физический Redmi Android13 — два теста/retry,
  manual/interactive, rotation/Home/resume/отмена теста, phone Stop, 270s/841frames,
  все cleanup COMPLETE. После неё исправлены накопительные Android background
  budgets (два новых JVM-теста), повторная матрица выполняется на итоговом APK76ce… .
- Итоговая core-сборка: физический Redmi, установленный wheel — COMPLETE, три
  MEASURED попытки battery/memory/battery#2, 8/8 wire/audit checks; 14/14 bootstrap
  security checks, включая ordinary UID, подпись, TTL/replay, debuggable=false,
  отсутствие run-as, удаление обоих собственных APK. Подробные хеши, найденные
  исправления, исходные и итоговые reports: [evidence](evidence/r2-core-01/REPORT.md).
- Добавлен [ADR-014](../33_ARCHITECTURE_DECISIONS.md#adr-014--многотестовое-ядро-usb-12),
  обновлены contracts README и [команды запуска](../../README.md#многотестовое-ядро--r2-core-01).
  Полная обязательная физическая матрица ещё выполняется, DONE не выставлен.

## 2026-12-09 — завершение R2-CORE-01 по Redmi-критериям

- Итоговая core-сборка0.3.0/USB1.2.0, SHA25676ce97b7863e607a8934abfa7efbc54847e0cb9fe92021ebdff7818f8454e76d,
  certificate a2f1…edb3ed, debuggable=false. Зафиксирована копия вне Git; после
  фиксации native-код/сборка не менялись между итоговыми аппаратными проверками.
- Redmi M2101K6G Android13/API33, установленный Python wheel: реальные battery+RAM,
  повтор батареи с историей, manual source/interactive action, progress/observations,
  rotation/Home/Resume, отдельная cancel и следующий тест, общий Stop, skip,
  consent/user/background/session timeouts, USB loss/recovery, force-stop только
  своего проверенного APK. Измерений без согласия/после отмены/потери USB нет.
- Длительный живой обмен: 150s до cancel, 698 отправленных / 696 полученных кадров,
  dedup bounded512. Первая memory попытка CANCELLED, battery MEASURED, retry memory
  сохранена. Фоновый timeout в этом комбинированном запуске не засчитан из-за гонки
  fallback harness; отдельный запуск подтвердил BACKGROUND_TIMEOUT. Испытательный
  fallback исправлен, повторный длинный аппаратный запуск не выдаётся за проведённый.
- Итоговый release-bootstrap 14/14; wire/replay/log audit8/8. Сохранённые debug и
  release0.2.0 физически проверены после core: оба COMPLETE / 7 readings / cleanup
  COMPLETE; legacy release replay/log checks3/3. Старые схемы v1.0/v1.1 без изменений.
- Финальная проверка: отсутствуют все три собственных package, reverse0, receipts0,
  experiment receipts0, device lock отсутствует, raw serial в evidence не найден.
- Автоматика: 446 Python / 173 JVM, Ruff, debug/legacy/core/probe lint/build,
  wheel/pip check успешны. Lint0 errors / warnings6+3+11+3. Реальный hard cap15min
  физически полностью не выжидался: fake clock900s, аппаратный session profile60s;
  prolonged transport физически >150s. Отдельные [evidence/ограничения](evidence/r2-core-01/REPORT.md),
  [review протокол](evidence/r2-core-01/REVIEW.md), команды — README.
- CORE **DONE по техническим критериям**, review результата Ильгаром PENDING.
  ARCH **REVIEW** до Pixel8 Android16 перед общей демонстрацией; CORE Pixel smoke,
  одновременная физическая пара/OEM и профильные permissions отдельно NOT_RUN.
  R1 не принят, MVP-02 BLOCKED. R2-UI-01 не начат, нужен отдельный допуск; UI/Compose,
  расширенная диагностика, сервер/БД/R3/R4 не создавались. Commit/push/tag не выполнялись.

- Финальные дополнительные проверки: 69 Markdown / 414 относительных ссылок и
  anchors, 0 ошибок; git diff --check exit0. Все 40 package members итогового wheel
  совпадают с физически испытанной установкой .venv, 17 core JSON reports проходят
  строгую v1.2 validation. Frozen core SHA совпадает; verification.json и doc-links.json
  сохранены в evidence. Ключей и APK среди Git-файлов нет.

## 2026-12-10 — R2 — R2-UI-01

- Ильгар принял результат CORE и отдельно подтвердил план/реализацию Windows GUI.
  ARCH REVIEW/Pixel8 Android16 до общей демонстрации сохранён; R1 не принят,
  MVP-02 BLOCKED. Прочитаны требования,19 иллюстраций и существующие контроллеры.
- Созданы application/Bench, Qt Presenter и переиспользуемые Widgets/светлая тема,
  навигация, выбор/скан телефона, APK preflight, режимы, попытки, результаты,
  cancel/Stop/Finish, экспорт, settings/help/recovery. Qt/сокеты не смешаны,
  blocking I/O в workers; выбранный serial/transport проверяется до установки.
- Экспорт bench.technical1.0 оборачивает прежние контракты; замороженный контекст,
  whitelist bookkeeping, рекурсивный запрет путей/известного serial. MEASURED не PASS,
  null объясняется, источники/версии отдельно, новый PC-checkbox для каждой сессии.
- GUI зависимости6.12.1 установлены только в .venv, hash-lock/licenses зафиксированы.
  Runtime подготовки скопирован из существующего SDK/JBR в .venv, ключи не копировались.
  jlink не подошёл из-за отсутствия jmods в runtime image; сохранены vendor notices.
  Запуск start-gui.cmd реально проверен; исправлены UTF8/CRLF, системные шрифты и palette.
- Минимальные CORE safety изменения: общий cleanup deadline25s, отменяемые subprocess,
  сохранение receipt при неподтверждённой установке. Android: fixed-delay watchdog
  вместо fixed-rate; остальные косметические lint/AGP изменения не выполнялись.
  Прежние APK сохранены; новый core SHA6cc99e… проверен физически.
- Redmi GUI: COMPLETE с battery/memory/retry; manual+interactive PARTIAL (прочие
  battery поля null), cancel отдельного теста с сохранением результатов, общий
  Windows Stop CANCELLED/cleanup COMPLETE. USB loss INTERRUPTED/PENDING; первая
  recovery попытка DEVICE_NOT_FOUND не засчитана, повторная адресная GUI-очистка COMPLETE.
  Закрытие окна до согласия:0 измерений, CANCELLED/cleanup COMPLETE,6,37s.
- 463 Python passed;173 JVM (107+11+55),0 failures/errors; Ruff check/format,
  wheel build/install/pip check, debug/legacy/core/probe lint/build успешны.
  Android lint0 errors/22 warnings (было23); классификация и факты в evidence.
  Первый добавленный offscreen close test завис на модальном подтверждении, прогон
  прерван; подтверждение изолировано в unit-test, физический Windows-диалог проверен.
- Реальные Windows screenshots сохранены, включая отсутствие телефона, scan,
  процесс, историю, итог и настройки. Qt process scale100/125/150 проверен без
  изменения глобального DPI Windows; Stop/Finish доступны. Ранние несовершенные
  shots сохранены отдельно, не выдаются за итоговый дизайн.
- Финальный аудит Redmi: own core package отсутствует, reverse0/receipts0/locks0.
  [Матрица/артефакты/ограничения](evidence/r2-ui-01/REPORT.md),
  [review PENDING](evidence/r2-ui-01/REVIEW.md), [ADR-015](../33_ARCHITECTURE_DECISIONS.md#adr-015--windows-widgets-поверх-многотестового-ядра),
  команды в README. R2-UI-01 DONE по техническим критериям, review интерфейса Ильгаром
  ещё не проведён. Dark/system и поставочный installer отложены; Pixel/второй ПК/
  OEM-пара в новом GUI NOT_RUN. Не начинались Compose, новые тесты, сервер/БД/R3/R4.
  Commit/push/tag не выполнялись. Следующий шаг — review; UI-02 только по новой команде.

## Шаблон записи
- Дата, этап, ID, исполнитель:
- Изменённые файлы / контракт:
- Команды и фактический результат (exit code / краткий вывод):
- Аппаратная проверка: модель, Android, версия сборки, обезличенный результат:
- Что не проверено / почему:
- Статус задачи и открытые блокеры:
- Commit SHA (после разрешения) / ссылки на evidence:
- Следующее действие текущего этапа:
