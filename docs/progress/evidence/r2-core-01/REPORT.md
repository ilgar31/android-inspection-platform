# R2-CORE-01 — журнал физических и автоматических доказательств

09.12.2026. **DONE по техническим критериям CORE на Redmi**, результат принят Ильгаром 10.12.2026; не приёмка заказчиком. Redmi M2101K6G / sweet_global,
Android 13 / API 33. Pixel 8 Android 16 — NOT_RUN, обязательный долг до общей
демонстрации R1 + R2. R2-ARCH-01 остаётся REVIEW, MVP-02 BLOCKED.

## Сборки

[Core artifact](core-artifact.json): APK 0.3.0/USB1.2, debuggable=false,
SHA-256 `76ce97b7863e607a8934abfa7efbc54847e0cb9fe92021ebdff7818f8454e76d`.
Certificate `a2f1a50a86d8207c65d560f434e224a7b6fa5284730f93f987a9fcc039edb3ed`.
[Прежние baseline](baselines.json) сохранены вне Git, без ключей/паролей/бинарников.

Первая исследовательская core-сборка SHA `c7dc258365c2190ef7f2c184739dd63af85bb85e1b317c305c192e9ddafe66e6`
подтвердила базовый цикл/повтор, manual/interactive, поворот/Home/отмену, Stop и
270s ожидания с 841 кадром/направление. Эти отчёты сохранены под исходными именами
без `final-`; они не подменяют повторную приёмку итоговой сборки. После них исправлен
накопительный Android background budget и исключён расход user budget в фоне;
оба случая покрыты JVM-тестами. Итоговый APK фиксируется отдельно.

## Подтверждённое на итоговой сборке

| Сценарий | Факт | Evidence |
| --- | --- | --- |
| Два теста / retry | battery.basic #1, memory.basic #1, battery.basic #2 в одной сессии, разные run/sample, MEASURED; COMPLETE, cleanup COMPLETE | [Wire audit](final-wire-audit.json) |
| Повтор доставки / конфликт | Идентичный кадр не создал попытку; новая команда с повторным run_id отклонена RUN_REUSED | [Wire audit](final-wire-audit.json) |
| Replay / собственные логи | Завершённый bootstrap остаётся CLOSED; token/payload/signature не найдены в наблюдаемых argv/ADB outputs/собственном PID-log/отчёте | [Wire audit](final-wire-audit.json) |
| Bootstrap / ordinary UID | 14/14 true, оба собственных APK удалены | [Security](final-bootstrap-security.json) |
| Manual / interactive / lifecycle | Реальный manual charge отдельно от API, чтение RAM только после действия; configuration/Home/resume без повторного согласия/потери попытки, cleanup COMPLETE | [Manual/background](final-manual-interactive-background.json) |
| Общий Stop | CANCELLED, активное ожидание и очередь остановлены, 0 измерений, cleanup COMPLETE | [Stop](final-phone-stop.json) |
| Нет согласия | PHASE_TIMEOUT, неподтверждённые attempts без результатов, cleanup COMPLETE | [Consent timeout](final-consent-timeout.json) |
| User timeout | Memory ERROR без измерений, следующий battery MEASURED, cleanup COMPLETE | [User timeout](final-user-timeout.json) |
| Явный skip | Memory SKIPPED, battery MEASURED; не PASS | [Skip](final-skip.json) |
| USB loss / возврат | INTERRUPTED, 0 измерений, cleanup PENDING; после возврата того же устройства COMPLETE | [Разрыв](final-usb-loss.json), [очистка](final-usb-recovery.json) |
| Длительный обмен / cancel / история | 150s до отмены, 698 отправленных / 696 полученных кадров; окно512. Memory#1 CANCELLED, battery MEASURED, memory#2 сохранена. Фоновый timeout в этом запуске НЕ засчитан: гонка с operator_no_response harness | [Endurance](final-endurance-cancel.json) |
| Background grace | BACKGROUND_TIMEOUT через фоновое ожидание, 0 измерений, cleanup COMPLETE | [Background timeout](final-background-timeout.json) |
| Потеря процесса | После повторной проверки подписи принудительно остановлен только свой APK; INTERRUPTED/CONNECTION_LOST, result=null, cleanup COMPLETE | [Force-stop](final-force-stop.json) |
| Общий session deadline | Профиль60s, SESSION_TIMEOUT во время реального ожидания, 0 измерений, cleanup COMPLETE | [Session timeout](final-session-timeout.json) |
| Debug baseline / USB1.1 | Замороженный debug0.2.0: COMPLETE, 7 Android API показаний, cleanup COMPLETE | [Debug smoke](legacy-debug-smoke.json) |
| Release baseline / USB1.1 | Замороженный release0.2.0: COMPLETE, 7 Android API показаний; replay/log audit true, cleanup COMPLETE | [Release smoke](legacy-release-smoke.json) |
| Остаточные ресурсы | Все три собственных package отсутствуют; reverse0, receipts0, experiment receipts0, device lock отсутствует; serial не найден в evidence | [Финальная проверка](final-resources.json) |

Обязательная Redmi-матрица CORE выполнена. Статус разработки DONE, review результата
Ильгаром PENDING. ARCH остаётся REVIEW; Pixel-долг не снят.
Все значения в аппаратных JSON получены с устройства/от реального действия владельца.
Ни заряд, ни MemoryInfo не являются заключением об исправности.

## Автоматика и регрессия

- Python: 446 passed; исходные 373 теста сохранены. Ruff check/format проходят.
- JVM: 173 passed (debug107 / legacy11 / core55), включая 30 общих contract fixtures
  и pure controller/worker/deadline/lifecycle/permission tests. [Счётчики](android-checks.json).
- Debug/legacy/core/probe сборки и lint успешны. Lint: 0 ошибок; предупреждения
  debug6 / legacy3 / core11 / probe3 (технические экраны и существующие замечания).
- Wheel собран и установлен только в проектную .venv, pip check успешен.
- Реальные localhost socket tests: публичный API session owner, два теста/retry,
  разрыв/cleanup, rolling replay >256 кадров, отмена собственного дочернего процесса.
- Контракты v1.0/v1.1 не изменены; новый v1.2 в отдельном namespace, downgrade запрещён.

Это не замена аппаратной матрице. Permission dialog для батареи/RAM не требуется;
camera/mic и профильные permissions физически NOT_RUN до соответствующих задач.
Второго физического аппарата одновременно сейчас нет; изоляция двух контекстов —
автоматика, не новая аппаратная проверка пары.

## Найденное и исправленное

1. Новый receipt содержал лишнее поле android_api: прежний strict cleanup обоснованно
   отклонял его. Поле убрано из receipt, API помещено в отчёт, strict verifier сохранён.
   Исправление проверено до первой установки core APK.
2. После длительной установки age device guard ошибочно отсчитывался с preflight:
   DEVICE_VALIDATION_TIMEOUT завершал приложение сразу после запуска. Freshness теперь
   начинается после проверенного ops.start. Connect budget также начинается после
   установки; общий session deadline не продлён. Интеграционный тест старого timestamp.
3. CLI --repeat-battery пытался повторять неподтверждённые interrupted attempts и
   маскировал исходную ошибку. Теперь ждёт terminal report; отдельная регрессия.
4. [Первый аудит скриптом](wire-audit-instrumentation.json) дал ложный отрицательный
   итог: подпись, возвращаемая приватным JDK IPC, считалась внешним stdout; callback
   общей очистки не был подменён audit-адаптером. Исправлен только испытательный скрипт:
   argv/stderr проверяются для всех процессов, внешние outputs включая собственный
   PID-log отдельно от private signing IPC; последнее проверяется на token/payload.
   Подпись не публикуется. Повторный аудит: 8/8 true, отчёт COMPLETE/cleanup COMPLETE.

## Ограничения и воспроизведение

[Команды CLI/harness](../../../../README.md#многотестовое-ядро--r2-core-01),
[полная матрица](../../../stages/R2_CORE_01.md),
[ADR-014](../../../33_ARCHITECTURE_DECISIONS.md#adr-014--многотестовое-ядро-usb-12).
Production signing/credentials остаются отдельным решением ADR-013. Локальный dev
ключ вне Git; ограниченный аудит своих данных не является forensic-аудитом всей ОС.
Приватные cleanup receipts не публикуются, содержат идентичность выбранного телефона,
но не token/измерения. После USB loss только cleanup того же аппарата и новая сессия.
GUI/Compose/нагрузка/сервер/БД не реализовывались. Commit/push/tag не выполнялись.


5. В комбинированном lifecycle harness операторский fallback65s пересёкся с
   фоновым grace30s после позднего Home. Длительность/frames/cancel подтверждены,
   background timeout честно не засчитан. Fallback увеличен до120s и не применяется
   к уже PAUSED; отдельная короткая проверка подтвердила BACKGROUND_TIMEOUT.

[Протокол review задачи](REVIEW.md) подготовлен по milestone template; согласование
заказчиком и разрешение UI не выдавались. Полная физическая проверка 15 минут
не проводилась: hard cap900s проверен fake clock, реальное исполнение session deadline
проверено на профиле60s, длительный обмен — >150s. Совместимость второго физического
устройства одновременно, Pixel/OEM, production signing и профильные permissions
остаются явно перечисленными ограничениями, не утверждением универсальности.
