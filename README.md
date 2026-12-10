# Android Inspection Platform — документация v1.4, стенд R1/R2

Внутренняя self-hosted система диагностики и оценки Android-смартфонов для нескольких торговых точек. Реализованы MVP-01, MVP-03 и прототип MVP-04: собственный APK, батарея через Android API, авторизованная USB-сессия и cleanup. Это стенд разработки R1/R2, не готовый продукт и не offline-режим. MVP-02 исследован, но BLOCKED: бесплатный разрешённый источник цен и покрытие рынка не подтверждены. Рубеж R1 не принят.

## Текущий допуск v1.4 — R2

Ильгар 08.12.2026 разрешил R2 без отдельного контрольного созвона R1. Общая
демонстрация **R1 + R2**, согласования с Денисом ещё не было; R1 не принят.
MVP-01/03/04 сохраняют DONE, MVP-02 BLOCKED и продолжается параллельно диагностике
с начала R2: Pixel 8 128 ГБ → несколько моделей → широкое покрытие.

R2 предусматривает переиспользуемые PySide6/Compose UI по существующим макетам,
мастер, корпус/грейд, обязательный CPU/RAM, исследование GPU/I/O, локальный расчёт
и технический отчёт. Коэффициенты/уценки настраиваются без исходников, реальные
значения ещё не согласованы; тестовые явно отмечаются. Ручной импорт реальных
предложений — резерв, не автоматический источник. Нет источника/правил — цена null.

**Windows GUI реализован:** двойной клик по [start-gui.cmd](start-gui.cmd).
[Инструкция GUI](#windows-gui--r2-ui-01), [настоящие скриншоты и проверки](docs/progress/evidence/r2-ui-01/REPORT.md).
Debug MVP-04 сохранён. Отдельный release-эксперимент R2-ARCH-01 работает на Redmi
M2101K6G Android 13: три полных battery roundtrip, проверки безопасности, Stop/фон,
таймаут без согласия, USB loss и восстановление адресной очистки.
Обязательный Pixel 8 Android 16 пока недоступен: задача не DONE, выбор метода
для всего R2 остаётся предварительным. [Матрица и evidence](docs/progress/evidence/r2-arch-01/REPORT.md).

Решение Ильгара 09.12.2026: ARCH остаётся REVIEW, Pixel-приёмка отложена до общей
демонстрации R1 + R2; разрешено независимо продолжить CORE на основании Redmi.
[План R2-CORE-01](docs/stages/R2_CORE_01.md) полностью подтверждён: реализованы
многотестовое ядро USB 1.2, core APK 0.3.0 и CLI; обязательная Redmi-матрица выполнена.
CORE принят Ильгаром 10.12.2026. R2-UI-01 реализован по отдельному подтверждённому плану. Compose/новые модули/сервер/БД не начинались.

- [Активный R2 и зависимости](docs/stages/R2_DIAGNOSTICS.md)
- [Состояние и допуски](CURRENT_STAGE.md)
- [Общая демонстрация: протокол PENDING](docs/progress/R1_R2_REVIEW.md)
- [Промпты v1.4](PROMPTS.md)

## Windows GUI — R2-UI-01

В текущем окружении откройте **start-gui.cmd двойным кликом** из корня проекта.
Либо из PowerShell:

```powershell
.\start-gui.cmd
# Альтернативы:
.\scripts\run-gui.ps1
.\.venv\Scripts\python.exe -m desktop_bench gui
```

1. Подключите тестовый телефон data-кабелем, разблокируйте, разрешите USB-отладку.
   Нажмите «Обновить», выберите конкретный аппарат. Unauthorized требует подтверждения
   RSA на телефоне; offline — переподключения. Защитные настройки не отключайте.
2. «Получить характеристики» читает только технические данные выбранного телефона.
   Перейдите «К диагностике». APK обнаруживается автоматически; другой путь задаётся
   в «Настройках» → «Сохранить настройки». «Проверить APK» проверяет подпись и Android.
3. Выберите режимы, подтвердите разрешение владельца на установку/удаление,
   нажмите «Начать диагностику». Подтвердите штатную установку, затем отдельное
   «Разрешить диагностику» внутри Inspection на телефоне.
4. Автоматически читаются батарея и RAM. В ручном режиме сообщите **фактически видимый**
   заряд на телефоне; в интерактивном — нажмите «Начать чтение памяти» на телефоне.
   Можно повторить тест, отменить текущий или остановить всю сессию. История сохраняет
   предыдущие попытки. «Измерено» не означает полной исправности батареи/RAM.
5. Нажмите «Завершить и очистить», затем «Экспорт JSON» и выберите файл.
   Стоимость/грейд пока недоступны. Подробные источники/версии — «Технические сведения».
6. После потери USB сессия не возобновляется. Подключите **тот же** телефон,
   обновите список и нажмите «Завершить оставшуюся очистку». Очистка проверяет
   сертификат и удаляет только наш APK/свой канал. Если установщик ещё ждёт решения,
   сначала отмените его запрос или дождитесь завершения. Не удаляйте private receipts
   вручную. Исторический отчёт сохраняет PENDING, результат восстановления экспортируется отдельно.

Обычный запуск не требует терминала, Android Studio, отдельно установленного SDK/JDK.
В этой .venv уже подготовлен локальный runtime проверки подписи. Нужны доступный ADB,
готовый core APK 0.3.0/USB1.2 и development identity, подготовленная разработчиком.
Настройки APK/ADB сохраняются локально, результаты не сохраняются в БД. При закрытии
активного окна подтвердите Stop; очистка ограничена по времени, при отсутствии телефона
остаётся PENDING для следующего запуска. Не запускайте одновременно CLI и GUI на одном телефоне.

Подготовка **нового окружения разработчиком**, после базовой .venv из разделов ниже:

```powershell
.\.venv\Scripts\python.exe -m pip install --require-hashes -r requirements-gui.lock
.\scripts\build-release.ps1
.\scripts\prepare-gui-runtime.ps1
.\.venv\Scripts\python.exe -m build --wheel --no-isolation
.\.venv\Scripts\python.exe -m pip install --no-deps --force-reinstall dist/android_inspection_r1-0.1.0-py3-none-any.whl
```

Подготовка runtime копирует существующие инструменты только в `.venv/inspection-runtime`,
не меняет глобальное окружение и не переносит ключи. Это developer bundle, не готовый
дистрибутив. [Версии, SHA256 и лицензии](docs/DEPENDENCIES_GUI.md).
Светлая тема реализована; тёмная/системная отложены. Pixel 8 Android16 и второй ПК
не проверены в GUI; ARCH по-прежнему REVIEW.

Проверки из корня:

```powershell
.\scripts\check.ps1 -PythonOnly
.\scripts\build-release.ps1
# Только при готовности оператора подтверждать установку/согласие:
$env:PYTHONPATH = 'apps/desktop-bench/src;packages/contracts/src'
.\.venv\Scripts\python.exe scripts/gui-hardware-check.py --scenario run
# Другие отдельные циклы: --scenario manual или cancel.
# USB-тест требует согласованных отключения и возврата кабеля:
.\.venv\Scripts\python.exe scripts/gui-interruption-check.py usb
```

GUI-harness нажимает наши Windows Widgets, но не подменяет ADB или измерения.
Телефонные установки/согласие остаются ручными; автоподбор первого устройства
применяется только этим операторским harness, в обычном GUI выбор явный.
[Матрица, настоящие скриншоты, ограничения](docs/progress/evidence/r2-ui-01/REPORT.md).

## Signed release — R2-ARCH-01

Из корня в PowerShell; установленный JDK 21 и Android SDK используются локально.
Скрипт создаёт отдельную **разработческую** PKCS12 identity в
`%LOCALAPPDATA%/AndroidInspectionR2/development-identity`, доступную только текущему
Windows-пользователю. Ключ/пароль не входят в Git, APK или wheel; пароль не передаётся
в argv. Production-ключ не согласован. Не копируйте identity в репозиторий.

```powershell
.\scripts\build-release.ps1
.\.venv\Scripts\python.exe -m build --wheel --no-isolation
.\.venv\Scripts\python.exe -m pip install --no-deps --force-reinstall dist/android_inspection_r1-0.1.0-py3-none-any.whl
.\.venv\Scripts\python.exe -m desktop_bench adb devices --show-serials
$phoneSerial = 'СЕРИЙНЫЙ_НОМЕР_ВАШЕГО_ТЕСТОВОГО_ТЕЛЕФОНА'
$releaseApk = 'apps/android-diagnostics/release-experiment/build/outputs/apk/release/release-experiment-release.apk'
.\.venv\Scripts\python.exe -m desktop_bench apk-release inspect --serial $phoneSerial --apk $releaseApk
.\.venv\Scripts\python.exe -m desktop_bench apk-release run --serial $phoneSerial --apk $releaseApk --owner-consent
```

Подтвердите штатную установку, если ОС её запрашивает. После отдельного запуска
экрана Inspection R2 нажмите **«Разрешить диагностику»**. До этого батарея не читается.
`--owner-consent` означает разрешение установки и последующего удаления только
нашего проверенного APK; он не заменяет кнопку в приложении. Если установка
запрещена, CLI выдаёт `INSTALL_FAILED_USER_RESTRICTED`; защиту не отключать.

Release-пакет `org.androidinspection.diagnostics.release` имеет отдельную подпись,
`debuggable=false`, bootstrap не использует run-as. Старый debug-пакет не мигрируется
и не удаляется. Проверяются закреплённый сертификат из локальной identity, имя,
версия/Android; перед удалением установленный APK независимо извлекается и проверяется.
Результат `COMPLETE/PARTIAL` — технические показания, не PASS здоровья аккумулятора.

После USB loss ожидается `INTERRUPTED`, `cleanup=PENDING`. Подключите **тот же**
телефон, подтвердите USB-отладку и выполните адресную очистку; диагностика не возобновляется:

```powershell
.\.venv\Scripts\python.exe -m desktop_bench apk-release cleanup --serial $phoneSerial --apk $releaseApk --receipt 'ПОЛНЫЙ_ПУТЬ_ИЗ_СООБЩЕНИЯ.json'
```

Исследовательские аппаратные проверки (не запускать без готовности оператора):

```powershell
# Два собственных APK, обычный чужой UID, подпись, TTL, replay; без измерений
.\.venv\Scripts\python.exe -X utf8 scripts/release-security-check.py --serial $phoneSerial --owner-consent
# Полная сессия; дополнительно replay завершённой сессии и только собственный лог APK
.\.venv\Scripts\python.exe -X utf8 scripts/release-roundtrip-check.py --serial $phoneSerial --owner-consent
# Не давать согласие на телефоне: ожидаем отсутствие результатов и таймаут
.\.venv\Scripts\python.exe -X utf8 scripts/release-roundtrip-check.py --serial $phoneSerial --owner-consent --scenario timeout --consent-seconds 5
# USB: после AUTHENTICATED отключить кабель; до этого ничего не нажимать
.\.venv\Scripts\python.exe -X utf8 scripts/release-roundtrip-check.py --serial $phoneSerial --owner-consent --scenario usb
```

При незавершённой очистке двух APK первый скрипт печатает отдельный receipt:
повторите его с `--owner-consent --cleanup-receipt 'ПУТЬ.json' --serial $phoneSerial`.
Receipts приватные, без токенов/показаний; общий lock запрещает параллельную сессию
на этом устройстве. Серийные номера и сырые логи в Git не добавлять.
Подробности угроз, версии bootstrap и ограничений — [ADR-013](docs/33_ARCHITECTURE_DECISIONS.md#adr-013--release-bootstrap-эксперимент).

Отрицательные сценарии также доступны с `--scenario stop` (нажать Стоп) и
`--scenario background` (Домой). Их ожидаемый exit 3 означает отрицательный исход
сессии; проверяйте код причины, пустые results и cleanup, не один exit code.
Случайное согласие в отрицательном сценарии отменяет тест до запроса батареи с
`UNEXPECTED_CONSENT_FOR_NEGATIVE_TEST`; такой запуск не засчитывается как USB/таймаут.

R3/R4 LOCKED. Центральный сервер/БД/авторизация/worker — R3, React и сквозная
интеграция — R4. Временный R2 не является рабочим offline-режимом продукта.

## Исследование рыночных источников — MVP-02

08.12.2026 выполнен реальный HTTP-аудит 11 источников и проверены три репозитория.
Получение политик доступа доказано, получение рыночных цен — **не подтверждено**.
Подготовлены изолированный Python-инструмент, нормализация/фильтры, 50 поисковых
конфигураций с Pixel 8 128 ГБ и JSON/CSV с null вместо неизмеренных цен.
Работающего ценового адаптера нет: источники не допущены. Синтетические unit-тесты
не считаются рыночными измерениями. Исследовательский код не входит в wheel Bench.

- [Отчёт, сравнение источников и блокеры](docs/research/mvp-02/REPORT.md)
- [Команды повторения и проверки](docs/research/mvp-02/README.md)
- [Фактические HTTP-результаты](docs/research/mvp-02/runs/2026-12-08-01/audit.json)
- [JSON результатов](docs/research/mvp-02/runs/2026-12-08-01/report/results.json)

Без сети: `.\.venv\Scripts\python.exe -m research.market_sources sources`.
`collect --source avrora` возвращает BLOCKED/exit 2 до сети. Для продолжения
нужны условия бесплатного получения/хранения/обработки хотя бы одного канала.

## Собственный APK и USB roundtrip — MVP-04

Проверено на тестовом Pixel 8 / Android 16 (API 36) с разрешения владельца. APK
`org.androidinspection.diagnostics`, версия **0.2.0**, работает только пока виден
его экран. Установка и последующее удаление разрешаются явно; перед чтением батареи
владелец нажимает **«Разрешить диагностику»** на телефоне. «Стоп» отменяет проверку.
Мастер диагностики, фоновые службы и тесты R2 отсутствуют.

Собрать APK и Python wheel, выполнить регрессию и установить новый CLI в проектную `.venv`:

```powershell
Set-Location 'C:\Users\Mi\Projects\android-inspection-platform'
.\scripts\check.ps1 -JdkPath 'C:\Program Files\Android\Android Studio\jbr' -SdkPath "$env:LOCALAPPDATA\Android\Sdk"
.\.venv\Scripts\python.exe -m pip install --no-deps --force-reinstall dist/android_inspection_r1-0.1.0-py3-none-any.whl
```

Далее подключите разблокированный тестовый телефон data-кабелем, включите штатную
USB-отладку и подтвердите RSA-запрос. В PowerShell:

```powershell
$apkPath = 'apps/android-diagnostics/app/build/outputs/apk/debug/app-debug.apk'
.\.venv\Scripts\python.exe -m desktop_bench adb devices --show-serials
$phoneSerial = Read-Host 'Serial выбранного тестового телефона'
.\.venv\Scripts\python.exe -m desktop_bench apk inspect --serial $phoneSerial --apk $apkPath
.\.venv\Scripts\python.exe -m desktop_bench apk run --serial $phoneSerial --apk $apkPath --owner-consent --json
```

`inspect` не устанавливает приложение: проверяет подпись локального APK, package,
minSdk/версию, Android выбранного телефона и наличие собственного пакета. `run`
показывает ход установки в stderr, запускает APK и ждёт нажатия кнопки на телефоне.
Затем возвращает JSON в stdout и удаляет собственный пакет/канал. Без `--json`
показывается краткий читаемый результат. Без `--owner-consent` установки нет.

Доступны `--adb-path`, `--server-port`, `--sdk-path`, `--jdk-path`; глобальный PATH
не меняется. Нужны существующие SDK Build Tools 35.0.1 и JDK; tools/dependencies не
загружаются командой run. MinSdk=26, compile/target=35. Физически проверен API 36;
совместимость со всем диапазоном Android 8–16+ не заявлена.

**Результат:** семь показаний из ACTION_BATTERY_CHANGED: заряд (%), температура (°C),
напряжение (mV), состояние зарядки, источник питания, наличие и технология батареи.
У каждого — session/message ID, attempt, источник/версия, Android API, время,
MEASURED/UNKNOWN/ERROR, единица, evidence reference или причина. Нет значения — null;
нет ADB fallback, SOH или автоматического PASS исправности.

Сводка COMPLETE/PARTIAL означает завершённый обмен, ERROR — ошибку (включая
CONSENT_DENIED при «Стоп»), INTERRUPTED — потерю транспорта/heartbeat, CANCELLED —
Ctrl+C на ПК. Exit 0 только при COMPLETE/PARTIAL **и** cleanup COMPLETE; exit 2 —
preflight/нет согласия; exit 3 — ошибка, отмена или незавершённая очистка.
Состояние измерений и состояние cleanup проверяются отдельно.

### Потеря USB и восстановление очистки

При отключении APK сам закрывает работу по EOF/heartbeat, не продолжает новые
измерения и не переподключается. Bench инвалидирует сессию; чужой телефон не
выбирается. При недоступном USB невозможно удалить APK немедленно: будет **PENDING**,
а в stderr — путь к cleanup receipt. После подключения того же телефона и RSA:

```powershell
.\.venv\Scripts\python.exe -m desktop_bench apk cleanup --serial $phoneSerial --apk $apkPath --receipt 'ПОЛНЫЙ_ПУТЬ_ИЗ_СООБЩЕНИЯ.json'
.\.venv\Scripts\python.exe -m desktop_bench apk inspect --serial $phoneSerial --apk $apkPath
```

Ожидается cleanup COMPLETE и `installed: false`. Команда cleanup ничего не измеряет.
Receipt находится в профиле пользователя `AndroidInspectionR1/cleanup` под
LOCALAPPDATA. Он содержит только локальную привязку к телефону, пакет/сертификат и
собственное перенаправление: **без токена и результатов**. Не копировать receipts
в Git/чат — там есть serial. Незавершённая очистка блокирует новую сессию того же
телефона; после очистки receipt и lock удаляются. Это метаданные восстановления
очистки, не база диагностики или очередь offline-операций.

Секрет bootstrap передаётся по stdin через штатный `run-as` **только нашего
подписанного debug-пакета**, в приватный файл; APK читает и удаляет его. Если run-as
запрещён, обхода нет. Поэтому этот прототип не является release-поставкой.
Pinned certificate SHA-256 — публичный `android_bridge/signer.sha256`, не приватный
ключ. При другой подписи команда остановится: автоматически доверять новому ключу,
удалять чужой пакет, делать downgrade или выключать защиту нельзя.

Listener только 127.0.0.1; ADB reverse адресуется выбранному transport_id. Никакого
центрального API, открытого LAN-порта или разрешений на камеру/файлы нет. Единственное
Android permission — INTERNET для loopback socket. Секреты не передаются в am extras,
логах или отчётах. Подробности framing, HMAC, ACK/retry и версий —
[контракт](packages/contracts/README.md). Результаты автоматически не сохраняются;
реальные обезличенные доказательства — `docs/progress/evidence/mvp-04/`.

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
Позднее Ильгар самостоятельно проверил второй физический Android и подтвердил
успешный результат; MVP-03 **DONE**. Отдельные логи и модель второго аппарата не
предоставлены; подтверждение оператора отражено в BUILD_LOG. Для повторной проверки
с двумя разрешёнными тестовыми аппаратами:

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
Первоначальный каркас MVP-01 расширен в MVP-04 до одного экрана USB-сессии и
Android API батареи; текущий APK требует INTERNET только для локального сокета.
Установка/запуск на телефоне этими сборочными командами не выполняются; цикл
установки и удаления описан выше, в разделе MVP-04.
Debug-ключ не является согласованным ключом поставки; ключи остаются вне Git.
JUnit XML: `app/build/test-results/testDebugUnitTest/`; lint: `app/build/reports/`.

Python wheel: `dist/`; окружения, кэши, APK и ключи игнорируются Git.
После изменения контракта намеренно экспортировать схему командой
`.\.venv\Scripts\python.exe scripts/export-schema.py` из корня проекта,
согласовав версию и обновив общие примеры Python/Kotlin. Проверки схему не переписывают.

## Начать здесь

1. Открыть распакованный корень проекта в Codex локально. Прочитать [START_HERE](START_HERE.md) и [AGENTS.md](AGENTS.md).
2. Источник текущего состояния — [CURRENT_STAGE.md](CURRENT_STAGE.md); порядок — [PLANS.md](PLANS.md) и [четыре рубежа](docs/37_MILESTONES_DECEMBER.md). MVP-01/MVP-03/MVP-04 завершены; исследование MVP-02 — BLOCKED по допуску источников, ни один рубеж не принят.
3. Использовать [PROMPTS.md](PROMPTS.md). Работать небольшими задачами активного R2, параллельно продолжать MVP-02: UI, диагностика и локальная оценка. R3 — центральный сервер/БД/каталог/цены; R4 — интеграция готовых UI, веб-кабинет и сквозные испытания. Допуски R3/R4 не выданы.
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
| [31_MARKET_SOURCE_POC.md](docs/31_MARKET_SOURCE_POC.md) | Исследование MVP-02: R1, параллельно R2 |
| [32_IMPLEMENTATION_BACKLOG.md](docs/32_IMPLEMENTATION_BACKLOG.md) | Backlog разработки |
| [33_ARCHITECTURE_DECISIONS.md](docs/33_ARCHITECTURE_DECISIONS.md) | Журнал архитектурных решений (ADR) |
| [34_RELEASE_CHECKLIST.md](docs/34_RELEASE_CHECKLIST.md) | Контроль выпуска и передачи заказчику |
| [36_MVP_SCOPE.md](docs/36_MVP_SCOPE.md) | Границы первого релиза и отложенные функции |
| [37_MILESTONES_DECEMBER.md](docs/37_MILESTONES_DECEMBER.md) | Рубежи v1.4 и общая демонстрация R1 + R2 |
| [38_MVP_BACKLOG.md](docs/38_MVP_BACKLOG.md) | Исполнимые задачи MVP по рубежам |
| [39_MVP_ACCEPTANCE.md](docs/39_MVP_ACCEPTANCE.md) | Проверки и сценарий презентации |
| [40_COMMUNICATION_AND_CHANGE_CONTROL.md](docs/40_COMMUNICATION_AND_CHANGE_CONTROL.md) | Коммуникация, эскалация и согласование изменений |
| [41_DOCUMENTATION_AUDIT.md](docs/41_DOCUMENTATION_AUDIT.md) | Аудит согласованности v1.4 и история проверок |

## Управление разработкой

- [PLANS.md](PLANS.md) — канонический порядок этапов и ссылки на их задания.
- [CURRENT_STAGE.md](CURRENT_STAGE.md) — состояние задач и ручной шлюз.
- [PROMPTS.md](PROMPTS.md) — готовые запросы для Codex.
- [docs/stages/](docs/stages/) — задания этапов и отдельных задач с проверками и границами.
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

## Многотестовое ядро — R2-CORE-01

Отдельный подписанный core APK **0.3.0 / USB 1.2.0**. Debug и legacy 0.2.0/USB1.1
сохранены. Core и legacy используют один release package и устанавливаются по очереди;
чужая подпись/неявный downgrade запрещены. [Baseline хеши](docs/progress/evidence/r2-core-01/baselines.json),
[архитектура](docs/33_ARCHITECTURE_DECISIONS.md#adr-014--многотестовое-ядро-usb-12),
[план и приёмка](docs/stages/R2_CORE_01.md). GUI/Compose пока не реализованы.

Из корня репозитория в PowerShell, без глобальной установки зависимостей:

```powershell
.\scripts\build-release.ps1
$env:PYTHONPATH = 'apps/desktop-bench/src;packages/contracts/src'
$coreApk = 'apps/android-diagnostics/release-experiment/build/outputs/apk/core/release/release-experiment-core-release.apk'
.\.venv\Scripts\python.exe -m desktop_bench adb devices
.\.venv\Scripts\python.exe -m desktop_bench diagnose inspect --apk $coreApk
.\.venv\Scripts\python.exe -m desktop_bench diagnose run --apk $coreApk --owner-consent --repeat-battery
```

При нескольких телефонах добавьте `--serial '<выбранный serial из adb devices --show-serials>'`.
Владелец подтверждает системную установку, затем отдельно нажимает в Inspection
«Разрешить диагностику». Автоматически выполняются battery.basic, memory.basic и
повтор батареи. stdout — обезличенный JSON, stderr — состояние и подсказки.
MEASURED означает снятое показание, не PASS и не гарантию исправности.

Ручной заряд (только фактически наблюдаемый оператором) и интерактивная RAM:

```powershell
.\.venv\Scripts\python.exe -m desktop_bench diagnose run --apk $coreApk --owner-consent --battery-mode manual --memory-mode interactive
```

Введите реальный процент на телефоне, затем «Передать наблюдаемый заряд»;
для памяти нажмите «Начать чтение памяти». Остальные manual-поля null/UNKNOWN,
source=operator.reported. MemoryInfo показывает доступную ОС RAM, не проверяет
физическую исправность памяти. Полноценные аппаратные модули этой задачей не закрыты.

Безопасные сценарии приёмки (каждый устанавливает и удаляет собственный APK):

```powershell
# ПК отменяет ожидающий тест памяти, затем читает батарею
.\.venv\Scripts\python.exe -m desktop_bench diagnose run --apk $coreApk --owner-consent --scenario cancel-test
# Телефон: после согласия, НЕ начиная чтение памяти, нажмите общий Stop
.\.venv\Scripts\python.exe -m desktop_bench diagnose run --apk $coreApk --owner-consent --scenario stop
# User timeout: подтвердите согласие, кнопку чтения памяти не нажимайте
.\.venv\Scripts\python.exe -m desktop_bench diagnose run --apk $coreApk --owner-consent --scenario timeout --user-seconds 5
# Endurance: после согласия не нажимайте чтение, держите приложение открытым 4.5 min
.\.venv\Scripts\python.exe -m desktop_bench diagnose run --apk $coreApk --owner-consent --scenario endurance --user-seconds 300 --hold-seconds 270
# Физический security-аудит: два собственных APK, подтвердите обе установки; согласие не нужно
.\.venv\Scripts\python.exe scripts/release-security-check.py --core --apk $coreApk --owner-consent
# Дубликат доставки/reused run + только свои argv/PID-log/replay; обычное согласие нужно
.\.venv\Scripts\python.exe scripts/core-roundtrip-check.py --check-wire run --apk $coreApk --owner-consent
```

Для USB loss используйте `--scenario usb`: после согласия и появления «Начать чтение
памяти» отсоедините кабель, не запускайте чтение. Автовосстановления нет. Cleanup
остаётся PENDING до возврата того же устройства; CLI печатает приватный путь receipt:

```powershell
.\.venv\Scripts\python.exe -m desktop_bench diagnose cleanup --apk $coreApk --receipt '<путь из сообщения Cleanup PENDING>'
```

Receipt не публикуйте: это локальная идентичность устройства, без токена и показаний.
Очистка перепроверяет сертификат установленного APK, выбранный телефон, собственные
mapping и lock. Ctrl+C запрашивает общий Stop; отмена и ошибки возвращают ненулевой
exit code даже при успешной очистке. Отчёт и cleanup.status проверяются отдельно.

Для будущего UI: `DiagnosticSession(..., owner_consent=True).start()` неблокирующий;
`session.controller.subscribe()` выдаёт latest immutable snapshots. Контроллер имеет
start_test/retry_test/skip_test/submit_action/cancel_test/cancel_session/finish.
Сокет/ADB принадлежат SessionOwner; UI их не обслуживает. `wait()` вызывается вне UI thread.
Сессия ограничена 15 минутами; отдельные `--*-seconds` принимают только безопасные
границы контракта, действия/heartbeat их не продлевают. Новая сессия требует нового
согласия. Параметры permissions предусмотрены, но battery/RAM разрешений не требуют.


Комбинированная физическая проверка длительного обмена/отмены/фона через публичный API:

```powershell
.\.venv\Scripts\python.exe scripts/core-lifecycle-check.py --apk $coreApk --owner-consent
```

После установки и согласия держите приложение открытым, кнопку памяти не нажимайте.
Через 150s harness отменяет ожидание, реально читает батарею и создаёт новую попытку
памяти. Только после stderr `BACKGROUND_NOW` нажмите «Домой» и оставайтесь вне APK
более 30s. Ожидается BACKGROUND_TIMEOUT, отсутствие чтения памяти, сохранение прежних
попыток и cleanup COMPLETE. Это проверка защитной остановки, не дефект устройства.
