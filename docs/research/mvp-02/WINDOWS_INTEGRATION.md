# Подготовка интеграции Market Price Engine в актуальный Windows Bench

14.12.2026. Только инструкция, Windows GUI/Android/USB и основная ветка не изменены.
Пакет 0.1.1, [API и формула](../../../packages/market-price-engine/INTEGRATION.md).
План переноса: [PRICE_TRANSFER](PRICE_TRANSFER.md). Ручная демонстрация:
[MANUAL_IMPORT](../../../packages/market-price-engine/MANUAL_IMPORT.md).

## Фактические точки подключения

Локальная main HEAD=4811c48 содержит UI-01; рабочая папка android-inspection-platform
дополнительно содержит незакоммиченные POLISH/Compose/MVP-05, включая USB1.3.
Инструкцию сверять с этой рабочей папкой после фиксации её владельцем, а не с
устаревшими копиями diagnostic-кода из research/market-prices.

Проверены:
- application/bench.py: Bench, job(), generation, events, pool; scan/report/report_scan,
  report_serial, snapshot, selected; export_report() уже формирует bench.technical.
- gui/app.py: Presenter, QTimer poll(), существующая маршрутизация событий.
- gui/window.py: Window.settings_page(), summary_page(), render_results(); поля
  «Грейд», «Рыночная стоимость», «Стоимость выкупа» сейчас показывают «Недоступно».
- diagnostics/models.py: Snapshot с session_id, attempts_json, events_json.
- diagnostics/security.py: risk_summary для MVP-05 с restrictions/warnings/unverified.
- корневой pyproject.toml main: Pydantic2.12.5/jsonschema4.25.1, отдельный gui extra.

Все пути перечислены относительно apps/desktop-bench/src/desktop_bench основной папки.
Будущие изменения разрешать отдельно: никакой UI здесь не добавлен.

## Конкретный минимальный шаг интеграции

1. После разрешённого переноса установить отдельный engine-wheel в окружение Bench
   с --no-deps и pip check. Его Pydantic совпадает с текущим lock. Не заменять
   pyproject.toml/requirements основного checkout версиями исследовательской ветки.
2. Добавить в application/ отдельный pricing.py — адаптер сценария, владеющий
   registry, RulesService, MarketPriceEngine и текущим запросом/результатом. Ядро
   не импортирует этот адаптер. Минимальный интерфейс адаптера приведён ниже.
3. Bench.job() можно использовать для файлового импорта/коллектора; текущий max_workers=2,
   busy и generation уже защищают смену устройства. Для фоновых цен не создавать
   новый неограниченный pool. При смене устройства/session/query сбрасывать результат,
   игнорировать поздние ответы по generation+session_id+query hash.
4. Presenter передаёт команды и получает независимые DTO; Window только отображает.
   Запросы/файлы/JSON и расчёты не выполнять в UI-потоке. Для Stop не заявлять
   мгновенную отмену SafeTransport: текущий предел — bounded timeout запроса; не
   ставить новый refresh, пока предыдущий не завершён.
5. Добавить отдельную страницу «Ценообразование» без глобальной переделки POLISH:
   форма правил, версия/статус, предупреждения gaps, загрузка/сохранение и расчёт.
   В итоговой карточке отдельно рынок, наблюдаемая медиана, база, уценки и вилка.
6. Без зарегистрированных источников показать «Автоматический источник не подключён»,
   предложения пусты, цена и рекомендация null. Кнопка импорта — отдельный резерв.
7. Отдельно обновить команды сборки/запуска основного приложения, экспорт ценового
   результата и его тесты. Диагностический wire-контракт не изменять. Добавлять
   ценовую секцию можно только новой версией локального technical report либо отдельным
   pricing report; текущий bench.technical не расширять молча.

## Операции адаптера и вызовы существующего API

Имена слева — предлагаемые методы будущего application/pricing.py, не готовый новый класс.

| Операция Windows | Ядро / результат |
| --- | --- |
| select_variant(manufacturer,model,storage,condition,seller,ram,variant,region) | Query.model_validate; новый запрос сбрасывает старую цену |
| available_variants() | Только явный разрешённый локальный список/проверенные данные импорта; не серверный каталог |
| refresh_market() | engine.collect(query, permitted_providers), затем MarketSnapshot |
| import_market(path,mapping) | import_file + engine.analyze; complete/errors передать обязательно |
| show_market() | observed_median, market_price, statistics.q1/q3/minimum/maximum/count |
| show_quality() | quality, flags, freshness, oldest_fetched_at, oldest_source_updated_at, complete |
| show_offers() | snapshot.offers: title,price,url,segment,region,dates; evidence_offers — аудит до фильтров |
| load_rules(path) | RulesService.load(path), заменить сервис для engine либо update(current()) |
| current_rules() | engine.rules.current().model_dump(mode="json") |
| edit_rules(payload) | engine.rules.update(payload): ошибка оставляет прежние настройки |
| save_rules(path) | engine.rules.save(path): атомарная запись без рабочей БД |
| calculate_after_diagnostics(dto) | engine.quote(snapshot, DiagnosticResult.model_validate(dto)) |
| explain_quote() | reasons, lower/upper_explanation, rules_snapshot, market_snapshot |
| cached_market() | engine.cached(query, source_ids); отсутствие/ошибка/TTL видны отдельно |
| source_permission_changed(grant) | registry.set(grant), сброс видимой рекомендации, новый quote |

PriceProvider.discover_variants() сейчас возвращает UNSUPPORTED у generic feed:
нельзя рисовать список всего рынка на основании этого вызова. manufacturer/model/storage
выбираются явно. Код модели Android и data_total_bytes не являются доказанным
розничным названием и ёмкостью накопителя: data_total_bytes — размер раздела.
Не округлять его автоматически до 128/256 ГБ; оператор подтверждает вариант.

## Минимальный вход диагностики

DiagnosticResult требует snapshot_id, device{manufacturer,model,storage_gb},
measured_at, checks и подтверждённый condition. Дополнительные RAM/variant — если
они заданы в Query. Пустые/неизвестные значения не превращаются в измерения.

checks — словарь независимых ценовых кодов → PASS/FAIL/WARNING/UNKNOWN/NOT_RUN.
Список required_checks и blocking_checks задают реальные утверждённые правила.
measured_at — фактическое время доказательств, не время нажатия «Рассчитать».
Для разновременных обязательных проверок адаптер использует наиболее старую дату,
пока не появится отдельный контракт свежести по каждой проверке.

Нужно явно проверить принадлежность результатов выбранному serial/transport/session
внутри Bench. Эти идентификаторы не входят в пакет или ценовой отчёт. При смене
телефона/сессии прежний DiagnosticResult недействителен, даже если модель такая же.

`MEASURED` в попытке и `AVAILABLE` в метрике означают наличие данных, а не PASS.
`battery.basic`, `memory.basic` и MVP-05 не дают общего заключения об исправности.
Преобразование в PASS/FAIL требует конкретного согласованного оценочного правила и
evidence. Если такого правила нет — UNKNOWN, расчёт блокируется, если check обязателен.
Выбирать последнюю завершённую подтверждённую попытку; новая неполная/ошибочная
попытка должна оставлять явную неполноту, а не незаметно восстанавливать PASS старой.

Подтверждённые ограничения risk_summary.restrictions переносятся в critical_blocks.
unverified и manual_required нельзя считать снятыми ограничениями; обязательная
проверка остаётся UNKNOWN/NOT_RUN до штатного подтверждения. Не передавать IMEI,
переписку, личные данные или секреты bootstrap в ценовой DTO.

Полный грейдинг/корпус пока разрабатываются: grade=null, grade_groups=[] и пустые
grade_factors допустимы. Пока нет подтверждённых дефектов/зон, не добавлять
выдуманные defect_ids. Если владелец сделал грейд обязательным через factors,
отсутствие грейда должно блокировать расчёт, не включать нейтральный коэффициент.
`acceptance_allowed` ядра означает прохождение только переданных ценовых условий;
итоговую приёмку дополнительно блокируют неполная диагностика, cleanup, ограничения
Bench и будущие обязательные условия. Полный процесс продажи/выкупа здесь не реализован.

## Представление состояния

| Условие | Что отображать |
| --- | --- |
| NO_PROVIDERS/нет допуска | Нет автоматического источника; null, без числа 0 ₽ |
| Малое n/unknown/partial | Наблюдаемая медиана, причина непригодности; market_price и выкуп null |
| aging | Возраст и предупреждение; правила качества сохраняются |
| stale | Только историческое наблюдение, без рекомендации |
| Неудачный refresh | Ошибка последней попытки; прежнее наблюдение с датой, без выдачи за новый рынок |
| Снимок до 0.1.1 | Повторить импорт/сбор: нет полного evidence для достоверного пересчёта |
| DRAFT/TEST/нет диагностики | Рынок отдельно, рекомендация null с reasons |
| READY | Вилка и расшифровка; ручной канал обозначен; это не подтверждённая цена сделки |

Синтетический концептуальный пример из поручения не переносится в UI как данные.
Числа, количество предложений и факторы показываются только из текущего реального
snapshot/утверждённых rules. TEST/fixtures доступны только в автотестах.

## Приёмка будущей GUI-задачи

Автотестами адаптера проверить отсутствие источника, импорт пустого/малого/старого/
частичного файла, отзыв допуска, смену телефона/сессии/варианта, late event, ошибки
правил и сохранения, неизменность wire-контрактов и запрет PASS из MEASURED.
Операторский показ после доступа: телефон → диагностика → явный вариант → реальные
предложения → snapshot → утверждённые rules → выкуп → ссылки/объяснение → cleanup.
Ручной показ остаётся manual_import, автоматический критерий им не закрывается.
