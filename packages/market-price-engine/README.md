# Market Price Engine — R2-PRICE-01

Независимый Python-пакет для оценки предложений продажи смартфонов и расчёта
рекомендуемой вилки выкупа после диагностики. Живой источник не подключён,
MVP-02 остаётся BLOCKED. Рабочих демонстрационных цен и утверждённых коэффициентов нет.

Пакет не зависит от Windows GUI, desktop_bench, USB, Android, FastAPI или PostgreSQL.
Публичный API и план подключения: [INTEGRATION.md](INTEGRATION.md).
Допуски источников: [инструкция](../../docs/research/mvp-02/PRIORITY_SOURCE_ACCESS.md).

## Установка и проверки

Из корня `android-inspection-prices`, PowerShell. Используется существующее окружение
соседнего checkout; оно только исполняет команды. Создаётся отдельный локальный venv.
Никаких глобальных установок. После установки пакет работает без исходного checkout.

```powershell
$pricePython = (Resolve-Path '..\android-inspection-platform\.venv\Scripts\python.exe').Path
& $pricePython -B -m build --no-isolation --outdir .cache/price-engine-dist packages/market-price-engine
& $pricePython -B -m venv .cache/price-engine-venv
$priceCheck = (Resolve-Path '.cache/price-engine-venv/Scripts/python.exe').Path
& $priceCheck -m pip install --no-index --find-links ../android-inspection-platform/.cache/wheels --require-hashes -r packages/market-price-engine/requirements-runtime.lock
& $priceCheck -m pip install --no-index --no-deps .cache/price-engine-dist/android_inspection_market_price_engine-0.1.1-py3-none-any.whl
& $priceCheck -m pip check
& $priceCheck -m market_price_engine.cli --help
& .cache/price-engine-venv/Scripts/market-price.exe validate-rules --rules packages/market-price-engine/config/rules.draft.json
```

`rules.draft.json` не содержит полос/коэффициентов и не позволяет получить рекомендацию.
Для другой ОС используйте её собственные проверенные wheels, не этот Windows lock.

```powershell
& $pricePython -B -m pytest packages/market-price-engine/tests -c packages/market-price-engine/pyproject.toml -q -p no:cacheprovider
& $pricePython -B -m ruff check packages/market-price-engine
& $pricePython -B -m ruff format --check packages/market-price-engine
```

CLI работает без сетевого сбора. Схемы входных конфигураций:

```powershell
& .cache/price-engine-venv/Scripts/market-price.exe schema mapping
& .cache/price-engine-venv/Scripts/market-price.exe schema grants
& .cache/price-engine-venv/Scripts/market-price.exe schema query
& .cache/price-engine-venv/Scripts/market-price.exe schema diagnostics
```

После получения разрешённых реальных файлов, из каталога вне Git:

```powershell
& .cache/price-engine-venv/Scripts/market-price.exe import --feed private-evidence/prices/feed.json --mapping private-evidence/prices/mapping.json --grants private-evidence/prices/grants.json --query private-evidence/prices/query.json --rules private-evidence/prices/rules.json --diagnostics private-evidence/prices/diagnostics.json
```

Результат — JSON с рыночным снимком и объяснением расчёта. `manual_import=true`
обязателен для этого пути. Exit 0 означает пригодный рыночный снимок; статус
рекомендации проверяется отдельно. Exit 2 — нет пригодной цены либо вход не принят.
`validate-rules`: exit 0 — конфигурация валидна, включая DRAFT; это не её утверждение.
CLI не подставляет fixtures, не скачивает цены и не отправляет обращения.
Пошаговый сценарий своих реальных CSV/JSON: [MANUAL_IMPORT.md](MANUAL_IMPORT.md).
В 0.1.1 ручной импорт требует фактическую дату наблюдения: fields.fetched_at либо
mapping.observed_at. Повторный импорт не заменяет её текущим временем.

## Конвейер и качество

`PriceProvider` → `Page` → допуск → явные aliases → стабильные идентичности →
точный вариант/сегмент/наличие/срок публикации → IQR → статистика/качество → снимок.

Сегменты used/new/refurbished/defective и retail/private запрашиваются отдельно.
Неизвестные производитель/модель/накопитель/состояние/продавец не угадываются.
Неизвестный регион и дата публикации по умолчанию блокируют достоверную оценку.
Публичные ссылки обязательны. Даты с timezone; будущие даты исключаются.
Цена предложения всегда `asking_price`, не факт сделки.

Для 0 записей статистика null. Для 1–2 записей качество insufficient; для 3–9 — low.
Наблюдаемая медиана доступна отдельно от `market_price`. По умолчанию рыночная оценка
требует >=10 записей, полного получения, известного происхождения и отсутствия
блокирующих флагов. При >=30, >=2 подтверждённых независимых каталогах и fresh возможно high;
остальные пригодные выборки medium. Это эвристика, не измеренная точность рынка.

Квартили: линейная интерполяция inclusive/type 7; для одной записи Q1/Q3=null.
IQR применяется с n>=10 до отсечения; качество определяется по оставшейся выборке.
IQR/median >0,35 блокирует достоверную оценку. Публикация старше 30 дней исключается.
Свежесть по наиболее старому из fetched_at/известного updated_at:
<=24ч fresh; 24–72ч aging с флагом; >72ч stale с market_price=null.
Пороговые значения входят в `QualityPolicy` и в сам снимок.

Источник получения отличается от подтверждённого `origin_id` каталога продавца.
Дубли объединяются по source+ID, origin+ID или публичному URL, включая транзитивные
связи. Последнее наблюдение побеждает, в том числе снятие с наличия. При равном
времени и противоречивых фактах группа помещается в карантин IDENTITY_CONFLICT.
Совпадение цен само по себе не является дубликатом.

## Воспроизводимость и ограничения

`quote()` повторно проверяет текущий допуск, свежесть, полноту и предложения.
В 0.1.1 снимок сохраняет evidence_offers — допущенные наблюдения до очистки/IQR.
Повторная проверка начинается с этого evidence. Старый снимок без evidence_offers
читается, но для рекомендации требуется новый импорт/сбор.
Исходный снимок не переписывается: рекомендация содержит новый оценённый снимок,
ссылку на исходный ID, полную конфигурацию правил и время расчёта.
SourceGrant требует ссылку-идентификатор доказательства, нулевую плату, права,
способы и срок. Это локальная конфигурация подтверждения владельцем, не серверная
авторизация или автоматическая юридическая проверка. REVOKED/истечение/смена ревизии
немедленно исключают данные при новом расчёте; кеш с такими данными удаляется.

Кеш только в памяти, LRU <=128 снимков, TTL 900с, без БД и очереди синхронизации.
Ключ включает запрос, источники, политику и aliases. Неудачный refresh сохраняет
предыдущий снимок для наблюдения, но помечает ошибку, блокирует market_price
и не продлевает TTL. Публичный путь чтения — `engine.cached()`, не внутренний cache.get().
Автоматический снимок привязан collection_key к состоянию получения: quote()
отклоняет старый снимок после сбоя, вытеснения/истечения TTL или более нового обновления.

Синтетические fixtures находятся исключительно в tests, не входят в wheel/sdist;
маркер synthetic отклоняется в рабочем конвейере и импорте. Код не может доказать
подлинность произвольного предоставленного файла: оператор отвечает за его происхождение.
Ручной импорт не подтверждает автоматический источник.

Пока не проверены реальные остатки, precision, покрытие, повторные рыночные обновления
и точность относительно продаж. 50 конфигураций / 200 разметок / 7 дней сохраняются.
