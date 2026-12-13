# R2-PRICE-01 — отчёт реализации независимого ядра

12.12.2026. Worktree `android-inspection-prices`, ветка `research/market-prices`,
основа `d60896b`. Явное поручение Ильгара: реализовать подтверждённый план без
изменения Android, USB, Windows GUI и общих файлов состояния.

**Расчётное ядро: READY_FOR_REVIEW. Живой источник: BLOCKED.**
Полный R2-PRICE-01 и MVP-02 не объявляются DONE. Исследовательские результаты сохранены;
реальных рыночных цен в рабочем модуле пока нет.

## Реализовано

- Отдельный устанавливаемый пакет с публичным API, независимыми моделями и CLI.
- PriceProvider и типизированные Page/capability/error; конкретные API подключаются
  после допуска. Generic FeedProvider читает один явно разрешённый полный фид.
- XML/YML/CSV/JSON с явными полями/значениями, импорт только разрешённых реальных файлов.
- Контроль прав/нулевой платы/метода/периода/ревизии, запрет synthetic, отзыв допуска.
- Явная нормализация aliases без угадывания неизвестных характеристик;
  совместимое преобразование market-offer/1 → /2 без зависимости от research-пакета.
- Отдельные used/new/refurbished/defective и retail/private, фильтры, карантин,
  транзитивная дедупликация по источнику/каталогу/URL, карантин противоречивых дублей.
- Медиана, min/max, Q1/Q3, IQR, качество, актуальность, ссылки и неизменяемые снимки.
  Наблюдаемая медиана отделена от пригодной market_price. Нет данных/качества → null.
- Ограниченный временный кеш в памяти; TTL/LRU, предыдущий снимок при сбое,
  отдельная ошибка последней попытки, отзыв/смена ревизии убирают данные из использования.
- Валидируемые DRAFT/TEST/APPROVED правила, матрицы по модели/производителю,
  факторы состояния/грейда, связанные repair groups, процентные/фиксированные уценки,
  лимиты и округление вниз. Однозначный порядок описан в INTEGRATION и проверен тестами.
- Независимая модель диагностики с привязкой к варианту, обязательными checks,
  дефектами, покрытием грейда и критическими блокировками приёмки.
- Рекомендация содержит полные оценённый рыночный снимок и правила, время,
  исходный snapshot ID, выбранные/подавленные уценки и расчёт обеих границ.
- HTTPS-транспорт с allowlist, проверкой публичных IP и TLS, бюджетами,
  timeout/watchdog, остановкой на ограничениях; без redirects/retries/decompression.
  XML DTD/entities запрещены. Товарные URL не используются для сетевых запросов.
- Сохранены пошаговые инструкции и обращения к Где Слон?, Admitad, FarPost и магазинам.

## Созданные файлы

В `packages/market-price-engine/`:

| Группа | Файлы |
| --- | --- |
| Пакет/документация | pyproject.toml, MANIFEST.in, README.md, INTEGRATION.md, DEPENDENCIES.md, requirements-runtime.lock |
| Неутверждённая конфигурация | config/rules.draft.json — без рабочих коэффициентов |
| Публичные модели/допуск | src/market_price_engine/__init__.py, models.py, admission.py, providers.py |
| Конвейер | normalization.py, filtering.py, deduplication.py, statistics.py, quality.py |
| Расчёт/оркестрация | pricing.py, engine.py, cache.py, cli.py |
| Адаптеры | adapters/__init__.py, feeds.py, transport.py |
| Схемы | schemas/market-offer-v2.schema.json, market-snapshot-v1.schema.json, pricing-rules-v1.schema.json, price-diagnostics-v1.schema.json |
| Автотесты | tests/conftest.py, test_pipeline.py, test_pricing.py, test_feeds.py, test_cache_transport.py, test_integration.py, fixtures/synthetic.json |

В `docs/research/mvp-02/`: этот отчёт, MARKET_PRICE_ENGINE_PLAN.md,
PRIORITY_SOURCE_ACCESS.md, runs/2026-12-12-engine/checks.json.
Прежние offers.py/test_research.py и незакоммиченный второй срез исследования
уже существовали на входе. Эта задача их не переписывает и не включает автоматически
в какие-либо commit/merge. Общие CURRENT_STAGE/PLANS/BUILD_LOG не изменены по поручению.

## Проверки и доказательства

[Машиночитаемые результаты и SHA-256 сборок](runs/2026-12-12-engine/checks.json).
Локальные JUnit/выводы команд: `.cache/price-engine-checks/`.

| Проверка | Результат |
| --- | --- |
| Автотесты нового пакета | **121 PASS**, 0 failures/errors/skips |
| Существующая Python-регрессия текущего worktree | **341 PASS**, 0 failures/errors/skips |
| Ruff всего worktree | PASS |
| Ruff format check всего worktree | PASS, 69 файлов |
| JSON/схемы | JSON разобраны; четыре схемы совпадают с моделями, сериализации валидированы jsonschema |
| git diff --check | PASS |
| Build wheel + sdist без изоляционной загрузки зависимостей | PASS, версия 0.1.0 |
| Состав wheel/sdist | tests и fixtures отсутствуют в обоих архивах |
| Установка runtime | Только отдельный .cache/price-engine-venv, offline wheels с SHA-256 lock |
| Установка wheel / pip check / entry point | PASS |
| Изолированный smoke установленного wheel | market_price=null без данных; нет импортов Qt/desktop_bench/FastAPI/SQLAlchemy |

В тестах проверены малые/пустые выборки, неизвестные поля, некорректные деньги,
конфликты памяти/модели, сегменты, aliases/v1, дубли/коллизии, IQR/квартили,
свежесть/публикация, частичные ответы, транспорт/лимиты/отказы, XML DTD/entities,
кеш/ошибки обновления/отзыв, неправильные коэффициенты/пересечения/пробелы,
нижняя включительная граница, точность Decimal, связанные дефекты/грейд,
критические блокировки, другой вариант телефона, отсутствие диагностики/APPROVED.
CLI end-to-end проверен исключительно на временных синтетических входах внутри теста.
Это не evidence рыночных цен.

## Установка, запуск и интеграция

Полные воспроизводимые PowerShell-команды:
[README](../../../packages/market-price-engine/README.md#установка-и-проверки).
Публичный API с примерами чтения реальных файлов и GUI-интеграции:
[INTEGRATION](../../../packages/market-price-engine/INTEGRATION.md).

Установленный CLI в текущем окружении:

```powershell
.\.cache\price-engine-venv\Scripts\market-price.exe --help
.\.cache\price-engine-venv\Scripts\market-price.exe validate-rules --rules packages/market-price-engine/config/rules.draft.json
.\.cache\price-engine-venv\Scripts\market-price.exe schema diagnostics
```

Основные вызовы: RulesService.current/update/save, engine.analyze/quote/collect/cached,
registry.set. Сам GUI и адаптер существующего wire-контракта здесь не реализованы.
Новый локальный профиль не считается утверждённым из-за прохождения validate-rules.

## Что не испытано и что дальше

Не выполнялись сбор предложений/запросы цен, регистрации/обращения, живые API,
аппаратные Android/USB-сценарии, Android build/lint, GUI-интеграция и R3-сервер.
Они не изменялись. Python 3.12 и другие ОС отдельно не проверены.
Транспортные сценарии проверены тестовыми ответами, не запросами к площадкам.

Не измерены precision, рыночное покрытие, актуальные остатки, семь дней обновлений,
нулевые внешние затраты на 1000 успешных обновлений и соответствие фактическим сделкам.
Нет реальных APPROVED коэффициентов заказчика. Права источников подтверждает владелец;
проверка JSON не заменяет полученное разрешение или реальность входных данных.

Следующий шаг: Ильгар получает допуск у одного приоритетного поставщика по
[инструкции](PRIORITY_SOURCE_ACCESS.md), передаёт обезличенное подтверждение и формат.
Затем подключается конкретный адаптер, проверяются Pixel 8 128 ГБ и повторное получение,
после — несколько моделей и критерии 50/200/7 дней. Подключение GUI — отдельная задача
на актуальной основной ветке после разрешения; автоматический merge не выполняется.
Commit/push/tag не выполнялись.
