# R2-CORE-01 — многотестовое диагностическое ядро

09.12.2026. **IMPLEMENTED / DONE по Redmi-критериям; result review PENDING**. Ильгар полностью подтвердил план и допуск к реализации,
включая контроллеры, v1.2, core APK 0.3.0, таймауты и Redmi-матрицу. Ильгар разрешил переход
к CORE на основании физического Redmi, сохранив ARCH в REVIEW. План реализации
подтверждён; последующие UI/Compose/сервер/БД не разрешены. Pixel 8 Android 16 — обязательная отложенная проверка
ARCH **до общей демонстрации R1 + R2**, не причина остановить независимую разработку.
Состояния/допуски: [CURRENT_STAGE](../../CURRENT_STAGE.md),
[ADR-013](../33_ARCHITECTURE_DECISIONS.md#adr-013--release-bootstrap-эксперимент).

## Исходное состояние и границы

Результат реализации: [обезличенный отчёт и матрица](../progress/evidence/r2-core-01/REPORT.md),
[review PENDING](../progress/evidence/r2-core-01/REVIEW.md),
[команды](../../README.md#многотестовое-ядро--r2-core-01). Разделы ниже сохраняют
утверждённый план; DONE относится к CORE на Redmi и не закрывает ARCH/Pixel либо R2.

Прочитаны AGENTS/CURRENT_STAGE/PLANS, R2 stage/backlog/scope/acceptance, ADR-013,
BUILD_LOG, контракты v1.0/v1.1 и release-session/bootstrap. Отдельного CORE-документа
раньше не было; этот файл детализирует существующую задачу, не создаёт новый этап.
Чистый вход: HEAD 8aaf480, предыдущие изменения ARCH уже сохранены владельцем.
Python 3.13.14, ADB 35.0.2, подключён Redmi M2101K6G. APK в этой задаче планирования
не устанавливался; прежние 373 Python/118 JVM и физический evidence не повторялись.

Подтверждённые ограничения: protocol/app_version жёстко 1.1.0/0.2.0, только
battery.basic, attempt=1, один запуск, 120s/256 сообщений, onStop закрывает сессию.
Есть рабочие pinned signature/package, signed challenge/stdin, одноразовый HMAC,
loopback/owned reverse, device lock и адресная cleanup receipt. Их переиспользуем.

В CORE нет Windows GUI/Compose, камер, экрана, FRP/IMEI, нагрузки, полноценной
диагностики MVP-05–09, сервера/БД/каталога/цены. Новые runtime-зависимости исходно
не нужны. Только технические элементы существующего Android-стенда для согласия,
действия/числового ввода/отмены; продуктовый UI остаётся отдельной задачей.

## 1. Контроллеры и расширение модулей

Python `SessionController` — единственная точка команд CLI и будущего GUI:
start_session, start_test, retry_test, submit_action, cancel_test, skip_test,
cancel_session, finish; подписка на неизменяемые snapshots/events. Он владеет
планом, очередью, попытками и сведением результатов. Один активный телефон на
Bench, один выполняемый тест; независимые экземпляры в тестах не разделяют состояние.

Kotlin `SessionController` — ядро с теми же переходами и правилами протокола,
реестром исполнителей, отменой, deadline/watchdog и портами пользовательских действий.
Это одинаковая модель/fixtures, не попытка исполнять один код на двух языках.
Чистые модели/переходы не импортируют Qt, Compose, Activity или Context. Android API
живут в adapters; Activity только связывает события/команды и показывает согласие.

Один последовательный обработчик меняет состояние на каждой стороне. Отдельные
ограниченные workers обслуживают сокет, ADB identity guard и выполнение модуля:
ожидание CLI/Android UI или медленный ADB не блокирует heartbeat/Stop. Callback UI
не выполняет ADB/SDK чтения. Транспорт поставляет валидированные сообщения ядру.

`TestDescriptor`: уникальный test_code, test_version, result_schema_id, modes,
min API, необходимые permissions, профиль времени, foreground/resume policy.
`TestModule`: descriptor, capability probe, start(context), cancel, cleanup;
context даёт clock, cancellation, emit_event/measurement, request_user_action и
permission port. Реестр статический/явный: нет загрузки внешнего кода из сообщений.
Неизвестный/дублирующий code, неподдерживаемая версия/режим отвергаются до исполнения.

Добавление будущего модуля: descriptor/result schema + Android adapter + тесты,
регистрация на ПК/телефоне. Framing, authentication и state machine не переписываются.
Если появляется новый несовместимый тип сообщения/семантика — новая версия протокола.

## 2. Совместимость и bootstrap

Новый протокол **1.2.0**, отдельные Python/Kotlin DTO, schemas и fixtures. Схемы,
семантика и legacy-клиенты v1.0/v1.1 остаются неизменными. Нет скрытого преобразования
новых результатов в семь старых сообщений и нет автоматического downgrade.

| Путь | APK / protocol | Поведение |
| --- | --- | --- |
| Старый debug `apk` | 0.2.0 / 1.1.0 | Прежний battery/attempt=1, без изменения default |
| Legacy release `apk-release` | 0.2.0 / 1.1.0 | Прежний ARCH-механизм и lifecycle, отдельный legacy build output |
| Новый `diagnose` CLI | 0.3.0 / 1.2.0 | Многотестовый контроллер; явный core build output |

В release-experiment добавить два build flavor legacy/core с раздельными source sets,
manifest activity и output. ApplicationId и development certificate release остаются
прежними, versionCode core=3. Это варианты одного собственного приложения, не третий
продукт/новый ключ. Debug :app не переводится на core. Перед возвратом к legacy
обязательна cleanup core; запрет downgrade остаётся. Скрипт сборки документирует новые
outputs, не выдаёт старый путь APK за действующий после смены вариантов.

До изменения сборки сохранить текущие debug/release APK как неизменяемые baseline
в игнорируемом локальном каталоге, с SHA/version/certificate и commit 8aaf480.
Pixel-приёмка ARCH сможет использовать именно этот baseline. Legacy hardware scripts
получают явный --apk и совместимый default/путь: перенос outputs не должен сломать
существующие команды и recovery. После общего helper refactor baseline и новая legacy
сборка проверяются отдельно, старый evidence не переносится на новый hash автоматически.

ApkPolicy получает явные ожидаемые APK/version/activity/protocol с прежними default.
Новый core выбирается отдельной командой, версия проверяется до установки. Сохранить
доступную legacy-сборку ARCH для отложенной Pixel-приёмки; её SHA фиксировать отдельно.

Signed bootstrap v1 сохраняет структуру и RSA domain separation. Его protocol_version
проверяется по выбранному flavor/policy: legacy только 1.1.0, core только 1.2.0.
Общий gate допускает только явно заданный профиль, не произвольную версию. HMAC proof
для core включает `1.2.0` вместо `1.1.0`; signed protocol/version нельзя подменить.
Согласование capabilities происходит только после аутентификации. Signature pin,
shell+подпись challenge, TTL/одноразовость, выбранный transport, consent и cleanup
не ослабляются. Production credentials по-прежнему отдельное нерешённое решение.

## 3. Формат сообщений v1.2

Сохраняется 4-byte big-endian length + UTF-8 JSON ≤64 KiB, строгие типы/ключи,
лимиты глубины/строк, запрет NaN/дубликатов ключей. Envelope: protocol_version,
session_id, message_id, seq, type, test_code, attempt, timestamp, payload.
Для сообщений попытки payload содержит run_id и command_message_id; у session-level
событий поля test_code/attempt null. Точные payload schemas фиксируются до кода.

| Сообщение | Назначение |
| --- | --- |
| HELLO | APK/API, поддерживаемые descriptor/version/mode; до 32 компактных descriptors, каждый ≤1 KiB |
| SESSION_START / SESSION_READY | Согласованный набор тестов/режимов/бюджетов; видимое согласие телефона на этот scope |
| TEST_START | Уникальный run_id, test_code/version/mode, attempt и ограниченные параметры |
| TEST_EVENT | STARTED, PROGRESS, OBSERVATION, WAITING_USER, WAITING_PERMISSION, PAUSED/RESUMED; реальные события |
| ACTION_RESPONSE | Ответ на конкретный prompt_id/run_id; разрешённый actor/тип/диапазон, одноразовый ответ |
| TEST_CANCEL / TEST_SKIP | Адресная отмена текущей попытки / пропуск ещё не запущенной; reason и correlation |
| TEST_RESULT | Один терминальный результат попытки, measurements/observations, provenance, reason, criterion, время |
| SESSION_CANCEL / SESSION_COMPLETE | Немедленная остановка / согласованное завершение, затем cleanup |
| ACK / HEARTBEAT / ERROR | Доставка, liveness, только session/protocol errors; ошибка одного теста не убивает весь план |

TEST_EVENT прогресс nullable: у мгновенного API нет выдуманных 10/50/90 процентов.
OBSERVATION содержит действительно полученные частичные данные, не обещание PASS.
TEST_RESULT сохраняет source/method/source_version/test_version, единицы, nullable
значения, evidence reference и reason для каждого отсутствующего значения. Типы —
ограниченные number/integer/bool/text/enum по result_schema_id; bytes — целые без
потери точности JSON. Никаких свободных customer notes/IMEI/файлов/изображений.

ACK означает только получение, не успешный тест. Переданное сообщение при retry
сохраняет ID/seq/содержимое. Семантический старт подтверждается STARTED, исход — RESULT.
Порядок/направление сообщений проверяется state machine, а не только JSON Schema.
Завершённый результат ровно один; тот же ID с другим содержимым — protocol error.

ACTION_RESPONSE принимается лишь для активного prompt, ожидаемого endpoint и разрешённой
формы ответа. Permission callback только Android, обязательное SESSION_READY только
после реальной кнопки телефона; команда ПК не может имитировать согласие владельца.
Фактические действия телефона также попадают в историю событий с явным источником.

## 4. Состояния, попытки и конфликты

Сессия: PREFLIGHT → INSTALLING → AUTHENTICATING → AWAITING_CONSENT → READY ↔ RUNNING
→ COMPLETING/CANCELLING → CLEANUP → CLOSED. Терминальный outcome отдельно:
COMPLETE/PARTIAL/CANCELLED/INTERRUPTED/ERROR; cleanup независимо COMPLETE/PENDING.
Оценку/грейд устройства здесь не вычисляем.

Попытка: QUEUED → RUNNING ↔ AWAITING_USER/AWAITING_PERMISSION/PAUSED →
CANCELLING/FINISHED. Статус результата отдельно от состояния исполнения:

| Статус | Смысл |
| --- | --- |
| MEASURED | Реальное наблюдение без заключения об исправности |
| PASS / FAIL | Только результат с проверяемым versioned criterion/evidence; FAIL — дефект, не exception |
| ERROR | Ошибка исполнения, не диагноз железа |
| SKIPPED | Явный пропуск оператором с причиной |
| UNSUPPORTED | API/возможность отсутствует |
| UNKNOWN | Нет достаточного измерения/разрешения/подтверждения; null и причина |
| CANCELLED / INTERRUPTED | Явная отмена / незавершение из-за потери связи/среды |

Идентичность попытки: session + неизменяемый device context + test_code + attempt +
run_id + исходная команда; sample_id — реальное отдельное чтение. Retry создаёт новый
run_id/sample_id, attempt n+1; прежние snapshots/results не перезаписываются. Повтор
сетевой доставки не создаёт попытку. Latest attempt — ссылка, не удаление истории.

Одна активная попытка, следующие ждут. Cancel/terminal/action гонки сериализованы;
после terminal повтор cancel сообщает ALREADY_TERMINAL, не переписывает результат.
Ответ старому prompt, чужой test/run/session, второй start, новая команда с повторным
run_id и конфликтующими параметрами — отказ. Skip активного теста требует cancel.
Кнопка Stop на телефоне останавливает локально сразу, не ждёт разрешения ПК.
Session cancel завершает активную попытку, помечает неисполненные пункты и прекращает
всё выполнение. Если за 5s нельзя подтвердить остановку, следующий тест не стартует:
сессия завершается, доступный собственный APK force-stop/cleanup с проверкой подписи.

Бюджеты памяти: до 32 тестов, 10 попыток/test и 64/session, ≤32 измерений/result;
до 8192 сообщений/направление/session, dedup окно 512, pending ACK ≤32,
UI event ring ≤1024, report ≤2 MiB. Terminal history не вытесняется. Старый seq вне
dedup окна отвергается, а не применяется снова; run tombstones живут всю сессию.
Progress coalescing выполняется до выдачи message_id, не меняет уже отправленные кадры.
Переполнение — явный limit error/безопасная остановка, не бесконечная память.

## 5. Время и lifecycle

Предлагаемые default/границы, не нагрузочные профили; явные versioned settings,
монотонные часы на каждой стороне, fake clock только в тестах. Клиент не может
увеличить согласованные лимиты сверх локальной политики APK.

| Бюджет | Предложение |
| --- | --- |
| Install / ADB | Прежние ограниченные операции: install ≤120s, чтения 5–10s |
| Connect/auth | ≤60s с учётом срока токена; каждый шаг auth ≤5s, без продления TTL |
| Согласие | 60s; до согласия никаких измерений |
| Выполнение теста | Default 10s; descriptor 1..120s; battery/memory 10s |
| Ожидание действия/permission | 120s, максимум 300s по policy; пропуск/отказ всегда доступны |
| Непредвиденный фон | Grace 30s; измерения остановлены/приостановлены немедленно |
| Вся сессия | Абсолютно ≤15 min, включая ожидания; cleanup имеет отдельный bounded бюджет |
| Cancel settle / finish ACK | 5s / 8s, после чего безопасное завершение с явным статусом |
| Heartbeat / ACK | 2s / loss 8s; ACK 2s, не более двух повторов |

Execution clock может не считать явно AWAITING_USER/PAUSED, но суммарные user/background
бюджеты попытки и абсолютный session deadline не сбрасываются. Повтор prompt, поворот
экрана или heartbeat не продлевают сессию. Установка/очистка не выдаются за таймаут теста.

Core SessionOwner живёт в процессе Application, отдельном от Activity, только на время
активной сессии. Поворот/recreation перепривязывает технический экран к snapshot,
не выполняет повторный bootstrap/тест/согласие. Секреты не помещаются в Bundle,
saved state, Intent extras или файлы; при смерти процесса восстановить сессию нельзя.

Ожидаемый permission/settings переход связан с prompt_id/run_id и deadline; onPause
не трактуется автоматически как USB loss. После возврата проверяются текущая
попытка, actual permission и авторизация; старый callback не принимается. Неожиданный
Home/экран off останавливает измерения, уведомляет ПК и переводит в PAUSED; при живом
канале возврат ≤30s требует видимого подтверждения продолжения. Нерезюмируемый модуль
получает CANCELLED/UNKNOWN с причиной и новую попытку по действию оператора.

Не создаём foreground service/WorkManager и не обещаем, что ОС сохранит процесс
или сеть в фоне. При kill/heartbeat loss — INTERRUPTED, локальный watchdog останавливает
тест, токен инвалидируется. После USB loss нет reconnect/resume: только cleanup того
же аппарата и новая сессия/согласие. Android runtime permissions не выдаются фиктивно
и не запрашиваются ради демонстрации, если выбранные модули в них не нуждаются.

Основание разграничения lifecycle/permissions:
[Android lifecycle](https://developer.android.com/guide/components/activities/activity-lifecycle),
[permissions](https://developer.android.com/training/permissions/requesting).
Числа grace/deadline выше — предлагаемая политика приложения, не гарантия Android.

## 6. Реальные модули для приёмки

1. battery.basic automatic: обёртка существующего BatteryReader/normalize, семь
   Android API показаний; в v1.2 единый terminal result со структурированными полями.
   Прежние семь v1.1 сообщений не изменяются.
2. memory.basic automatic/interactive: короткий read-only
   [ActivityManager.MemoryInfo](https://developer.android.com/reference/android/app/ActivityManager.MemoryInfo)
   totalMem/availMem/threshold/lowMemory. Это OS-visible RAM/сигнал ОС, не тест
   устойчивости/скорости и не диагностика дефекта. Interactive вариант ждёт реального
   нажатия «Начать чтение» перед тем же API. Без root/личных данных/нагрузки.
3. Manual executor для существующего battery.basic: только фактически сообщённый
   оператором заряд 0..100 с телефона, source=operator.reported/method=manual;
   остальные не снятые поля null с причиной, не Android API и не PASS. Если процент
   нельзя наблюдать, UNKNOWN/skip. Это режим прежнего теста, не новый аппаратный модуль.

PASS/FAIL и ошибки/недоступность проверяются на явных synthetic unit adapters;
никаких fake-дефектов, эталонных процентов или тестовых результатов в рабочем APK.
Ни memory.basic, ни этот battery adapter не закрывают полный MVP-06.

## 7. Файлы и порядок реализации после подтверждения

| Шаг | Файлы / результат |
| --- | --- |
| A. Контракт | packages/contracts/src/inspection_contracts/core_bridge.py, v1_2/{message,session-report}.schema.json; fixtures/core-*; README, export-schema.py, pyproject package data; Kotlin CoreContracts.kt |
| B. Чистое ядро | apps/desktop-bench/src/desktop_bench/diagnostics/{models,registry,controller,timeouts}.py; Kotlin org/androidinspection/core/{Models,Registry,SessionController,Timeouts,Ports}.kt; общие transition fixtures |
| C. Транспорт | android_bridge/core_wire.py, core_session.py; при необходимости узкая параметризация wire.py proof/Ticket с default 1.1 и общим framing; identity/receipt helpers переиспользуются; Kotlin CoreBridgeClient/transport и общий auth helper с прежними golden cases |
| D. Release integration | apk.py/release.py policy/version; BootstrapGate/Provider параметризация профиля, release-experiment build.gradle/source sets/manifests/Application SessionOwner/CoreActivity; legacy/core output; scripts/build-release.ps1/check.ps1 |
| E. Модули и CLI | diagnostics adapters/cli.py + главный cli.py; Kotlin BatteryModule/MemoryModule/ManualBatteryModule и Android permission/lifecycle ports; минимальные native controls, не Compose/GUI |
| F. Проверки/документы | Python/Kotlin tests; scripts/release-security-check.py и release-roundtrip-check.py для сохранения legacy/default/--apk, новый core hardware harness; README, contracts compatibility, ADR дополнение, CURRENT_STAGE, BUILD_LOG, обезличенный docs/progress/evidence/r2-core-01/ |

Сначала DTO/fixtures/переходы, затем transport/socket integration, затем release и
реальные adapters, потом физическая матрица. После каждого блока — соответствующая
регрессия. Существующий wire/session не переписываются целиком ради обобщения:
общие primitives выделяются лишь там, где тестами подтверждается прежнее поведение.
CLI `python -m desktop_bench diagnose ...` реализован; [команды](../../README.md#многотестовое-ядро--r2-core-01).

## 8. Критерии приёмки и проверки

### Автоматика (обязательна)

- Все прежние 373 Python/118 JVM сохраняют успех; новые schemas соответствуют
  Python/Kotlin, positive/negative golden cases, старые версии не принимают новые
  сообщения. Auth proof/version tampering/unknown version не дают downgrade.
- Чистые state tests/fake clock: очередь, попытки, immutable history, три modes,
  адресный skip/cancel/общий Stop, error одного теста и следующий тест; отсутствие
  consent/неверный prompt не вызывает module.start.
- Все отдельные deadlines, 15min hard cap, паузы и budget abuse; >256 реальных
  transport messages проходят, bounded caches/queues и overflow контролируются.
- Дубликат кадра выполняет модуль один раз; modified duplicate, reused run,
  old attempt/session/prompt/seq, late result, cancel/result race отвергаются безопасно.
- Две simulated device sessions не смешиваются; timeout ADB не блокирует heartbeat,
  подмена/USB loss запрещают новые тесты; ACK доставки не превращается в успех теста.
- Lifecycle/config recreation/permission denied/stale callback/process loss;
  отсутствие API/null остаётся неизвестным. Permission dialog для батареи/памяти
  не нужен, поэтому реальные camera/mic permissions отдельно NOT_RUN до профильных задач.
- Security regression ARCH, pinned uninstall, ambiguous install/cleanup receipts,
  private token handling, no log/artifact secrets, no root/network fallback.
- Команды: pytest; ruff check/format --check; wheel build/pip check;
  Gradle debug/legacy/core JVM tests, lint, signed release + probe build;
  git diff --check, ссылки. Новые точные Gradle variant tasks фиксируются в реализации.

### Физический Redmi (обязателен для CORE)

На зафиксированном core APK/certificate без пересборки между проверками:

1. Signed non-debuggable install/handshake/consent один раз → battery.basic +
   memory.basic в одной сессии → два разных code/run, реальные значения → cleanup.
2. Повтор battery: attempt 2, новый sample, attempt 1 сохранён; все результаты
   привязаны к одному выбранному телефону, никаких API-значений из fixtures.
3. Interactive memory wait → подтверждение телефона → чтение; manual charge
   записан реально оператором с manual source либо честный UNKNOWN/skip.
4. Отмена отдельного ожидающего теста → CANCELLED → другой тест выполняется;
   Stop всей сессии до измерений и во время WAITING_USER → новые чтения не начинаются.
5. Без согласия, явный skip, ожидание user timeout и session deadline на коротком
   разрешённом тестовом профиле; обычный лимит >120s/больше 256 frames проверяется
   в живой безопасной ожидающей сессии без нагрузки и искусственных результатов.
6. Поворот экрана, Home/возврат/подтверждение, превышение background grace;
   проверяем связь и безопасность, не выдаём OS kill за успешно пережитую паузу.
7. Force-stop только собственного проверенного APK/USB disconnect → INTERRUPTED,
   остановка локально, pending cleanup до возврата того же устройства; никакого
   автоматического продолжения. Новый запуск — новая авторизация/согласие.
8. Повтор/конфликты команд через ограниченный harness, отсутствие второй попытки
   от delivery retry; audit только своих argv/outputs/PID-log/артефактов. Полная
   очистка пакетов/reverse/receipts/locks. Legacy debug/release smoke после core cleanup.

Вмешательство оператора — системные установки, согласие, manual/action, поворот,
Home, отключение/подключение по отдельному сигналу. Настройки защиты не отключать.
Если MIUI запрещает установку, прекратить автоматические повторы и зафиксировать
точный отказ; unit tests не заменяют эти аппаратные критерии.

### Pixel и статусы

ARCH остаётся REVIEW: полный legacy release/negative matrix Pixel 8 Android 16
отложен, обязателен до общей демонстрации. CORE Pixel smoke/lifecycle/permissions
помечаются отдельными NOT_RUN и должны быть проверены до демонстрации без заявления
об универсальной OEM-совместимости. Отсутствие Pixel само по себе не блокирует CORE
разработку/принятие Redmi-критериев по разрешению Ильгара. Оно не закрывает ARCH.

CORE DONE возможен по новым контрактам/автоматике и всей обязательной Redmi-матрице;
если она не выполнена — REVIEW с причиной. Перед демонстрацией Pixel-долг остаётся
отдельным обязательством. Любой подтверждённый дефект безопасности не считается
просто отложенной OEM-проверкой: зависимый запуск приостанавливается до исправления.

## Риски

Главные: незаметный downgrade, смешивание run/attempt после retry, гонка cancel/result,
heartbeat в блокирующем ADB, ожидания без абсолютного deadline, потеря lifecycle при
диалоге/rotation и ограничения MIUI на установку/фон. Снижение — явные flavors/versions,
один state writer, correlation и terminal guards, отдельный I/O/watchdog, bounded
history, fake-clock/real-socket tests и Redmi evidence. Production signing/парк OEM
остаются отдельными ограничениями ADR-013. Цена/нагрузка/UI этим планом не разрешены.
