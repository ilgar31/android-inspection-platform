# Текущее состояние разработки

> Документация v1.4; состояние обновлено 10.12.2026. R2 активирован по явной команде Ильгара без отдельного созвона R1. Согласования с Денисом ещё не было; это стенд разработки, не готовый продукт и не приёмка заказчиком.

- documentation_version: 1.4
- active_stage: R2
- stage_status: IN_PROGRESS
- task_in_progress: R2-UI-01
- task_mode: RESULT_REVIEW
- next_task: review результата R2-UI-01 Ильгаром; R2-UI-02 не начинать без подтверждения
- r2_core_entry_approval: GRANTED_BY_ILGAR_2026-12-09_WITH_ARCH_REVIEW
- r2_core_plan_approval: GRANTED_BY_ILGAR_2026-12-09
- r2_core_result_review: ACCEPTED_BY_ILGAR_2026-12-10
- r2_ui_plan_approval: GRANTED_BY_ILGAR_2026-12-10
- arch_pixel_acceptance: DEFERRED_REQUIRED_BEFORE_R1_R2_DEMO
- r2_entry_approval: GRANTED_BY_ILGAR_2026-12-08
- denis_alignment: PENDING
- r1_customer_acceptance: NOT_ACCEPTED
- combined_review: R1+R2_PENDING
- next_stage: R3
- next_stage_approval: NOT_GRANTED
- last_verified_commit: NONE
- demo_date: NOT_CONFIRMED

| Рубеж | Статус | Допуск / протокол |
| --- | --- | --- |
| R1 | IN_PROGRESS | MVP-01/03/04 DONE; MVP-02 BLOCKED; заказчиком не принят, показ объединён с R2 |
| R2 | IN_PROGRESS | Явный допуск Ильгара 08.12.2026 без отдельного созвона R1; общая демонстрация R1 + R2, согласование Денисом PENDING |
| R3 | LOCKED | нет |
| R4 | LOCKED | нет |

## Статусы задач
TODO / IN_PROGRESS / REVIEW / BLOCKED / DONE. DONE только с проверяемым доказательством в журнале. REVIEW — код готов, но не прошёл обязательную ручную/физическую проверку.

| ID | Рубеж | Статус | Доказательство / блокер |
| --- | --- | --- | --- |
| MVP-01 | R1 | DONE | [07.12.2026: журнал](docs/progress/BUILD_LOG.md#2026-12-07--r1--mvp-01): Python 78/78, Kotlin/JVM 74/74, wheel и чистый debug APK собраны; lint 0 ошибок / 5 предупреждений |
| MVP-02 | R1 | BLOCKED | [Отчёт 08.12.2026](docs/research/mvp-02/REPORT.md): реальный HTTP-аудит 11 источников; нет подтверждённого бесплатного разрешённого канала, рыночная выборка и покрытие не измерены. Реестр, код аудита/нормализации, 50 запросов, тесты и JSON/CSV подготовлены. |
| MVP-03 | R1 | DONE | [Закрытие по проверке владельца](docs/progress/BUILD_LOG.md#2026-12-07--закрытие-mvp-03-по-подтверждению-ильгара): Ильгар самостоятельно проверил второй физический Android и подтвердил успешный результат; ранее 198 Python / 74 Kotlin-теста и Pixel 8 evidence |
| MVP-04 | R1 | DONE | [Журнал 07.12.2026](docs/progress/BUILD_LOG.md#2026-12-07--r1--mvp-04): 264 Python / 107 Kotlin-тестов; Pixel 8 Android 16 — реальные roundtrip, повтор, Стоп, USB loss и восстановление cleanup; финальный установленный CLI exit 0, APK удалён, reverse и receipts очищены |
| R2-ARCH-01 | R2 | REVIEW | Signed release/non-debuggable, challenge + RSA + stdin ContentProvider, старый debug сохранён. 373 Python / 118 JVM, APK/wheel/lint проходят. Redmi Android 13: три COMPLETE, 14 bootstrap checks, Stop/фон/таймаут, USB loss + cleanup после возврата, replay и аудит собственных outputs/log; [матрица/evidence](docs/progress/evidence/r2-arch-01/REPORT.md). Решение Ильгара 09.12.2026: обязательную Pixel 8 Android 16 проверку провести позже, до общей демонстрации R1 + R2; NOT_RUN, не DONE. |
| R2-CORE-01 | R2 | DONE | USB1.2/core APK0.3.0, независимые контроллеры, очередь/попытки, реальные battery/memory, manual/interactive. 446 Python / 173 JVM, lint/build/wheel; вся обязательная Redmi-матрица, 14 bootstrap / 8 wire-audit checks, debug/release baseline smoke, cleanup всех своих APK/reverse/receipts. [Evidence](docs/progress/evidence/r2-core-01/REPORT.md), [review принят Ильгаром 10.12.2026](docs/progress/evidence/r2-core-01/REVIEW.md). ARCH REVIEW/Pixel-долг сохранены; R2-UI-01 отдельно разрешён. |
| R2-UI-01 | R2 | DONE | Технические критерии: PySide6 Bench, start-gui.cmd; 463 Python / 173 JVM, lint/build/wheel. Redmi: скан, два теста/retry, manual/interactive, cancel/Stop, USB loss/recovery, export, close 6,4s. [Evidence и ограничения](docs/progress/evidence/r2-ui-01/REPORT.md), [review Ильгаром PENDING](docs/progress/evidence/r2-ui-01/REVIEW.md). Pixel-долг ARCH сохранён. |
| R2-UI-02 | R2 | TODO | Kotlin/Compose: тема, согласие, прогресс, результаты, lifecycle и потеря USB |
| MVP-05 | R2 | TODO | — |
| MVP-06 | R2 | TODO | — |
| MVP-07 | R2 | TODO | — |
| MVP-08 | R2 | TODO | — |
| MVP-09 | R2 | TODO | — |
| R2-PRICE-01 | R2 | TODO | С начала R2 параллельно диагностике: локальный расчёт и настройки без правок кода; автоматическая выборка зависит от BLOCKED MVP-02 |
| R2-DEMO-01 | R2 | TODO | Общий показ R1 + R2, технический отчёт, evidence и ограничения; [протокол пока PENDING](docs/progress/R1_R2_REVIEW.md) |
| MVP-10 | R3 | TODO | — |
| MVP-11 | R3 | TODO | — |
| MVP-12 | R3 | TODO | — |
| MVP-13 | R3 | TODO | — |
| MVP-14 | R3 | TODO | — |
| MVP-15 | R4 | TODO | — |
| MVP-16 | R4 | TODO | — |
| MVP-17 | R4 | TODO | — |

## Открытые решения
- По явному решению Ильгара 09.12.2026 CORE можно разрабатывать на физически проверенной Redmi release-архитектуре, не дожидаясь Pixel. Это исключение из прежнего шлюза ARCH → CORE; ARCH остаётся REVIEW. Pixel 8 Android 16 обязателен до общей демонстрации R1 + R2. План и реализация CORE полностью подтверждены Ильгаром 09.12.2026; UI/MVP-05–09/сервер/БД не разрешены этим переходом. Отдельно 10.12.2026 Ильгар принял CORE и подтвердил план/реализацию R2-UI-01; UI-02 и последующие задачи пока не открыты.
- MVP-03 принят по самостоятельной проверке Ильгара со вторым Android. Обязательных открытых аппаратных критериев MVP-03 по текущей приёмке нет; реальный offline, неисправный драйвер/кабель, второй Windows-ПК и широкая OEM-матрица остаются NOT_RUN. Новых аппаратных испытаний в MVP-02 не было.
- На входе документационной задачи HEAD 5dd79c3 (MVP-02) уже существовал, main синхронизирован с origin/main, дерево было чистое. Исторические записи о прежних незакоммиченных результатах относятся к моменту их выполнения. В текущей задаче commit/push/tag не выполняются; last_verified_commit не меняется без нового кодового прогона.
- Для MVP-02 нужен документированный бесплатный фид/допуск и реальные данные. Он остаётся BLOCKED; автоматический критерий M09/MA-09 и источник для будущего MVP-13 не подтверждены. Контроль Pixel 8 128 ГБ → несколько моделей → широкое покрытие. Резервный ручной импорт разрешён как направление, не заменяет автоматический сбор. [Запрос допуска](docs/research/mvp-02/PERMISSION_REQUEST.md) не отправлен.
- R2 разрешён Ильгаром, не принят Денисом; [общий показ R1 + R2](docs/progress/R1_R2_REVIEW.md) ещё не состоялся. R3/R4 LOCKED, next_stage_approval относится к R3 и остаётся NOT_GRANTED.
- Реальные коэффициенты/уценки пока не согласованы; R2 предусматривает их настройку без правок исходников с явной маркировкой тестового профиля. Нет разрешённой цены/настроенных правил — null.
- CPU/RAM обязательны и требуют безопасной валидации. GPU/I/O исследуются без отмены полного backlog. ContentProvider прошёл эксперимент на Redmi, выбор предварительный до обязательного Pixel 8; [ADR-013](docs/33_ARCHITECTURE_DECISIONS.md#adr-013--release-bootstrap-эксперимент). Production signing и отдельные Bench credentials не согласованы; development key не ключ поставки.
- Не подтверждены источники цен, тестовый парк, второй ПК и сервер, точная дата созвонов, коэффициенты и режим выкуп/залог.
- Условия оплаты не фиксировать до согласования отдельно.
- Если требуется перенос, записать решение в протоколе; нельзя скрывать незавершённое.
