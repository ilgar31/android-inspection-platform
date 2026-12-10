# R2-CORE-01 — протокол review задачи

По [milestone template](../../../templates/milestone_review.md), для отдельной задачи,
не закрытие R2 и не общий показ заказчику.

- Рубеж / ID / фактическая дата: R2 / R2-CORE-01 / 09.12.2026.
- Разрешение реализации: Ильгар, подтверждённый план и дополнительные требования.
- Статус разработки: **DONE по техническим критериям и обязательной Redmi-матрице**.
- Статус review результата: **ACCEPTED_BY_ILGAR_2026-12-10**; приёмка заказчиком не проводилась.
- Версия / commit / тег: core APK0.3.0, USB1.2.0; рабочее дерево, commit/tag отсутствуют.
- Стенд: Windows, Python3.13.14, ADB35.0.2, JBR21.0.4, SDK35, Gradle8.9/AGP8.7.3/Kotlin2.2.10;
  Redmi M2101K6G Android13/API33, serial не публикуется.
- Артефакты: [хеш core APK](core-artifact.json), [прежние baseline](baselines.json).

| Критерий | Результат | Доказательство / ограничение |
| --- | --- | --- |
| Реестр, режимы, попытки, correlation и authority | PASS | Схемы v1.2, общие fixtures, Python/Kotlin controller tests, ADR-014 |
| Два реальных теста, retry без потери истории | PASS | final-wire-audit.json: battery#1/memory#1/battery#2 |
| Manual и interactive | PASS | final-manual-interactive-background.json; operator.reported отдельно от Android API |
| События/прогресс/ожидания | PASS | Сохранённые реальные TEST_EVENT, без придуманных процентов/измерений |
| Cancel test / общий Stop | PASS | final-endurance-cancel.json / final-phone-stop.json; следующая работа не запускается до подтверждения остановки |
| Consent/user/session deadlines и skip | PASS | final-consent-timeout.json, final-user-timeout.json, final-session-timeout.json, final-skip.json |
| Rotation/Home/Resume/background grace | PASS | final-manual-interactive-background.json, final-background-timeout.json |
| USB loss/process loss и cleanup recovery | PASS | final-usb-loss.json / final-usb-recovery.json / final-force-stop.json |
| Больше120s/256frames, bounded dedup | PASS | final-endurance-cancel.json: 150s до cancel, 698/696 кадров, cache512 |
| Release-bootstrap/security | PASS на Redmi | 14 bootstrap checks, 8 wire/audit checks; token/подпись не публикуются |
| Регрессия контрактов/сборки/линтеры | PASS | 446 Python, 173 JVM, lint0 errors; 23 lint warnings суммарно, wheel/pip check |
| Старые реальные APK после core | PASS | legacy-debug-smoke.json, legacy-release-smoke.json: оба COMPLETE / 7 readings / cleanup COMPLETE |
| Финальная очистка | PASS | final-resources.json: own packages absent, reverse0, receipts0, lock absent |
| Pixel8 Android16 / ARCH matrix | NOT_RUN | Явно отложено владельцем, обязательно до общей демонстрации; ARCH REVIEW |
| Физическая пара телефонов / профильные permissions | NOT_RUN | Текущие battery/RAM permissions не требуют; simulated контексты/permission ports в автоматике, OEM-парк не заявляется |

## Решения и замечания

Данные — реальные наблюдения/API, MEASURED не PASS. MemoryInfo не проверяет дефект RAM,
заряд/температура не подтверждают полную исправность батареи. Manual отсутствующие поля
остаются null. Нагрузки, UI/Compose, сервер/БД и рыночный движок этой задачей не реализованы.
Подробности исправленных ошибок, ограничений аудита/ключа: [отчёт](REPORT.md).
Полный 15min cap проверен fake clock; физический session deadline — на профиле60s.
MVP-02 остаётся BLOCKED. R1 не принят заказчиком, объединённый показ PENDING.

## Следующее действие

- Ильгар проверяет результат CORE; затем отдельный допуск к плану R2-UI-01.
- Разрешение на реализацию UI / следующий рубеж: **НЕ ВЫДАНО**.
- ARCH Pixel-долг до общего показа сохраняется; R3/R4 LOCKED.
- [Точные команды](../../../../README.md#многотестовое-ядро--r2-core-01).
- Commit/push/tag не выполнялись и не разрешены.
