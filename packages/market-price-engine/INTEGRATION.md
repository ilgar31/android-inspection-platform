# Публичный API и интеграция с Windows / будущим Price Worker

Модуль импортируется как `market_price_engine`. Windows GUI сможет использовать его
из сценария приложения вне UI-потока. Центральный scheduler/БД и GUI здесь не создаются.
Подключение к существующему диагностическому контракту — отдельная следующая задача.
Конкретный план для актуальных Bench/Presenter/Window, включая MVP-05/USB1.3:
[WINDOWS_INTEGRATION.md](../../docs/research/mvp-02/WINDOWS_INTEGRATION.md).
Ручной локальный сценарий: [MANUAL_IMPORT.md](MANUAL_IMPORT.md).

## Вызовы с реальными входами

```python
from datetime import UTC, datetime
from pathlib import Path
from market_price_engine import (
    AdmissionRegistry, DiagnosticResult, MarketPriceEngine, Query, RulesService,
)
from market_price_engine.admission import GrantFile
from market_price_engine.adapters.feeds import FeedMapping, import_file

private = Path("private-evidence/prices")
registry = AdmissionRegistry(
    GrantFile.model_validate_json((private / "grants.json").read_bytes()).grants
)
rules = RulesService.load(private / "rules.json")
engine = MarketPriceEngine(registry, rules)
query = Query(manufacturer="Google", model="Pixel 8", storage_gb=128,
              condition="used", seller_type="retail")
mapping = FeedMapping.model_validate_json((private / "mapping.json").read_bytes())
at = datetime.now(UTC)
page = import_file(private / "feed.json", mapping, registry, at=at)
market = engine.analyze(query, list(page.offers), at=at,
                        complete=page.complete, failures=page.errors)
diagnostics = DiagnosticResult.model_validate_json((private / "diagnostics.json").read_bytes())
quote = engine.quote(market, diagnostics, at=at)
result = quote.model_dump(mode="json")  # Decimal -> строки, даты -> ISO 8601
```

Вызов без данных `engine.analyze(query, [], at=at)` возвращает market_price=null.
Проверять отдельно observed_median, market_price, quality/flags и статус рекомендации.
Нельзя показывать historical market_price как текущий без quote()/cached().

| API | Назначение |
| --- | --- |
| `RulesService.current()` | Независимая валидированная копия текущих правил |
| `RulesService.update(dict_or_model)` | Проверить и заменить настройки; ошибка сохраняет прежние |
| `RulesService.save(path)` / `.load(path)` | Атомарная запись / чтение JSON без БД |
| `engine.analyze(query, offers, ...)` | Проверить допуск и построить рыночный снимок |
| `engine.quote(snapshot, diagnostics, ...)` | Перепроверить рынок и рассчитать выкуп |
| `engine.collect(query, providers, ...)` | Ограниченный цикл автоматического получения |
| `engine.cached(query, source_ids, ...)` | Проверить TTL/допуск и вернуть наблюдение из памяти |
| `registry.set(grant)` | Изменить текущий допуск, включая отзыв |
| `from_v1(raw, ..., availability=...)` | Явно преобразовать исследовательский market-offer/1 |

## Конфигурация правил и порядок применения

Деньги на входе — Decimal/целое/десятичная строка, RUB с точностью до копейки.
Бинарные float, bool, NaN, infinity, отрицательные цены отклоняются.
Проценты/факторы — до 8 знаков после запятой; фактор в [0,1], процент в [0,100].
Вычисления выполняются Decimal с локальной точностью 50, без промежуточного округления.

1. Требуются APPROVED, approval_ref, effective_at <= сейчас, непустой список
   required_checks и пригодный market_price. TEST/DRAFT всегда дают рекомендацию null.
2. DiagnosticResult должен соответствовать производителю/модели/накопителю и
   запрошенным дополнительным признакам. Обязательные checks должны иметь
   подтверждённый PASS/FAIL/WARNING; UNKNOWN/NOT_RUN не измерения. Проверяются возраст
   диагностики, явные critical_blocks и blocking_checks с FAIL/WARNING.
   Критическая блокировка сохраняет цену рынка, но запрещает рекомендацию/приёмку.
3. Сначала выбирается область: модель+производитель → производитель → общее правило.
   Затем полоса [lower, upper). Пробел в более приоритетной матрице блокирует расчёт,
   не переключает его молча на общую матрицу. Пересечения одной области запрещены;
   gaps перечисляет rules.warnings(). Последняя полоса может не иметь верхней границы.
4. База каждой границы = рынок × соответствующий buy_percent /100.
5. Факторы состояния и грейда преобразуются в процент уценки 100×(1−factor).
   Для каждого применяемого дефекта есть Adjustment(id, groups, percent, fixed).
   Неизвестный defect_id блокирует расчёт. Конфигурация факторов, если задана,
   должна содержать текущее состояние/грейд.
6. Группы грейда включают diagnostic.grade_groups — перечень реально учтённых
   диагностических/ремонтных групп. При настроенном грейд-факторе отсутствие этого
   перечня блокирует расчёт. При информационном грейде grade_factors оставляют пустыми.
7. Кандидаты сортируются по денежной уценке от ВЕРХНЕЙ базы (по убыванию), затем по ID.
   Кандидат принимается, если ни одна его группа ещё не учтена. Остальные попадают
   в suppressed_adjustments. Общий выбор применяется к обеим границам: это исключает
   двойной учёт и сохраняет lower<=upper. Это детерминированное правило выбора,
   не задача максимизации суммы всех возможных комбинаций уценок.
8. D = сумма принятых процентов с max_percent_deduction; F = сумма фиксированных
   уценок с max_fixed_deduction. final=max(0,base×(1−D/100)−F).
   max_total_deduction_percent дополнительно ограничивает общую потерю относительно базы.
9. Результат каждой границы округляется ВНИЗ до rounding_step. Общий предел потери
   применяется до округления; округление может уменьшить сумму ещё менее чем на шаг.

В объяснении: база, выбранные/исключённые уценки, суммы до/после лимитов,
сумма до округления и итог. Рекомендуется менять version при каждой правке правил.
Правила сохраняются целиком в результате; изменение настроек не меняет старый результат.

## Диагностическая модель

`DiagnosticResult`: schema_version, snapshot_id, device:DeviceVariant, measured_at,
checks, defect_ids, critical_blocks, condition, grade, grade_groups.
Нет IMEI, serial, персональных данных или импорта desktop_bench. Будущий адаптер
приложения обязан привязать результаты к выбранному устройству и конкретной сессии,
перевести результаты проверок и repair_group без выдуманных PASS.

## Фиды и будущие API

FeedMapping задаёт format, records_path, fields, constants, values. XML/YML пути
относительно корня, например shop.offers.offer; поля @id и param:Название поддерживаются.
JSON — явный путь к массиву; CSV — заголовки, UTF-8/UTF-8 BOM, явный delimiter.
Произвольные поля/структуры не распознаются угадыванием. constants допустимы только
для подтверждённого смысла каталога; нельзя маркировать смешанный каталог как used.
Некорректные записи делают Page частичным; число rejected_records учитывается отдельно.
Для manual_import задаётся fields.fetched_at (поле реального времени наблюдения)
или observed_at в FeedMapping для всего файла. Константами/values перезаписать
fetched_at нельзя. Публичные dates published_at/updated_at не равны времени импорта.
Автоматический fetch использует время собственного запроса, а не поля стороннего фида.

Для автоматического фида: FeedProvider(mapping, Endpoint(...), registry, transport).
Endpoint содержит SecretStr URL и отдельные точные allowed_host/allowed_path.
Фидовые URL/ключи задаются доверенной локальной конфигурацией вне Git.
URL товара и next-cursor не могут заставить FeedProvider открыть произвольную страницу.

SafeTransport: HTTPS:443, публичные DNS/IP, закрепление проверенного IP при соединении
с TLS hostname validation, без proxy/cookie, редиректов, ретраев и распаковки.
По умолчанию 8с общий бюджет DNS/запроса, 1MiB, 4 запроса на экземпляр и пауза 5с.
Сжатые ответы отклоняются. DNS worker daemon перестаёт ожидаться по timeout;
зависший системный DNS-вызов может завершиться позже, сетевой запрос при этом не начинается.
401/403/429/challenge останавливают транспорт. Тело, заголовки, токены и приватные URL
в результат/логи не попадают. XML: запрет DTD/entities, UTF-8, ограничение глубины/числа узлов.

Экземпляр транспорта представляет ограниченный эксперимент. Для следующего
разрешённого обновления оператор создаёт новый после согласованного интервала;
автоматического обхода остановки/лимитов нет. Политику частоты будущий scheduler
получит из допуска источника. Engine.collect ограничивает страницы/общее число записей
(по умолчанию 4/10000), обнаруживает циклы cursor и помечает неполноту.

Для API реализуется PriceProvider: healthcheck, discover_variants, fetch_page,
fetch_updates, normalize. Неподдерживаемые функции возвращают UNSUPPORTED.
Конкретные endpoint, auth и pagination подключаются после допуска, без пустых
успешных адаптеров «Где Слон?», Admitad или FarPost. Server Price Worker позже
заменит оркестрацию/хранение, сохранив модели и чистые расчёты.
