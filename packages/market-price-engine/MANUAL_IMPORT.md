# Локальная демонстрация с собственными реальными предложениями

Это резервный ручной импорт, не автоматический источник. Здесь нет выдуманных цен,
числа объявлений или утверждённых коэффициентов. Для числовой демонстрации нужны
свои разрешённые записи, действующий допуск и отдельно согласованные правила.
Если их нет, корректная демонстрация — отсутствие цены и причины блокировки.

## 1. Подготовить приватные входы

Установить 0.1.1 по [README](README.md). В корне проекта создать
`private-evidence/prices/` (игнорируется Git). Не использовать tests/fixtures.

CSV в UTF-8/UTF-8 BOM, запятая, одна строка заголовков:

```csv
id,url,title,manufacturer,model,storage_gb,condition,seller_type,price,currency,region,availability,published_at,updated_at,observed_at,origin_offer_id
```

Заполнять только проверенными предложениями: стабильный ID, публичный HTTPS URL без
query/секретов, точная модель и накопитель, состояние, retail/private, цена продажи RUB,
город и подтверждённое active. Нельзя брать цену выкупа, рассрочку или услуги.
Неизвестные данные не заполнять догадками. Даты — ISO 8601 с timezone.
observed_at — когда фактически проверили/получили предложение; не время запуска CLI.
Повторный запуск через несколько дней не делает старый файл свежим.

JSON — та же схема полей, массив offers. Цены десятичными строками, storage_gb целым.
Пустой файл имеет вид ниже; предложения добавляет сам оператор из разрешённых данных:

```json
{"offers": []}
```

CSV не должен содержать дубли заголовков, лишние столбцы, фото, контакты, IMEI и
личные данные продавцов. Идентификаторы должны соответствовать Identifier из схемы.
Не переименовывать происхождение разных витрин одной сети в независимые магазины.

## 2. Задать явную карту полей

`mapping.json`, значения source_id/permission_revision/origin_id должны совпадать
с вашим документированным допуском. Нижеследующие имена — идентификаторы шаблона,
не утверждение существования источника или разрешения.

```json
{
  "source_id": "owner-source",
  "permission_revision": "owner-permission-1",
  "parser_version": "owner-mapping-1",
  "format": "csv",
  "records_path": "offers",
  "fields": {
    "external_id": "id", "url": "url", "title": "title",
    "manufacturer": "manufacturer", "model": "model", "storage_gb": "storage_gb",
    "condition": "condition", "seller_type": "seller_type", "price": "price",
    "currency": "currency", "region": "region", "availability": "availability",
    "published_at": "published_at", "updated_at": "updated_at", "fetched_at": "observed_at",
    "origin_offer_id": "origin_offer_id"
  },
  "constants": {"origin_id": "owner-catalogue"}
}
```

Для JSON поменять только format на json; records_path=offers остаётся. Не задавать
одно поле одновременно в constants и fields. Для неизвестных дат/ID JSON использует null;
в CSV пустые ячейки необязательных полей преобразуются в null.
Альтернатива observed_at в каждой строке — единая фактическая дата observed_at в
mapping; приоритет у даты строки. Дата публикации остаётся отдельной: неизвестная
published_at по умолчанию блокирует достоверную оценку даже при известном observed_at.

## 3. Допуск, запрос и правила

Сначала экспортировать схемы:

```powershell
.\.cache\price-engine-venv\Scripts\market-price.exe schema grants
.\.cache\price-engine-venv\Scripts\market-price.exe schema mapping
.\.cache\price-engine-venv\Scripts\market-price.exe schema diagnostics
```

`grants.json` по умолчанию `{"grants": []}` — импорт будет заблокирован.
После настоящего подтверждения добавить SourceGrant с source_id/revision,
status=APPROVED, evidence_ref, valid_from/until, zero_cost/processing/retention/
commercial_use=true, methods=[manual_import], origin_ids=[подтверждённый каталог].
automated_access для этого сценария не требуется. Не создавать фиктивное согласие
лишь ради получения результата. Дубликаты source_id в grants.json запрещены.

`query.json` для контрольной конфигурации:

```json
{"manufacturer":"Google","model":"Pixel 8","storage_gb":128,"condition":"used","seller_type":"retail"}
```

Цена/характеристики из ADB здесь не подставляются; точную розничную конфигурацию
подтверждает оператор. Для частников seller_type=private, для другого состояния —
отдельный запрос. RAM/variant задать, если существенны для сравнения.

Скопировать config/rules.draft.json в приватный каталог и настроить по согласованным
реальным правилам. Полосы, проценты, required_checks, уценки и effective_at — ваши.
Статус APPROVED и approval_ref допустимы только после фактического утверждения.
DRAFT/TEST можно валидировать; числовую рабочую рекомендацию они не включают.
Порядок применения и лимиты: [INTEGRATION](INTEGRATION.md#конфигурация-правил-и-порядок-применения).

## 4. Импорт и просмотр

PowerShell из корня проекта, переменные обозначают только локальные пути:

```powershell
$priceCli = (Resolve-Path '.cache/price-engine-venv/Scripts/market-price.exe').Path
$pricePrivate = Join-Path (Get-Location) 'private-evidence/prices'
& $priceCli validate-rules --rules (Join-Path $pricePrivate 'rules.json')
$priceOutput = & $priceCli import --feed (Join-Path $pricePrivate 'feed.csv') --mapping (Join-Path $pricePrivate 'mapping.json') --grants (Join-Path $pricePrivate 'grants.json') --query (Join-Path $pricePrivate 'query.json') --rules (Join-Path $pricePrivate 'rules.json')
$priceExit = $LASTEXITCODE
$priceOutput | Set-Content -LiteralPath (Join-Path $pricePrivate 'result.json') -Encoding utf8
$priceResult = $priceOutput | ConvertFrom-Json
$priceResult.market.offers | Select-Object title,price,url,condition,seller_type,fetched_at
$priceResult.market.statistics
$priceResult.market | Select-Object observed_median,market_price,quality,flags,manual_import
$priceResult.market.exclusions
$priceResult.quote | Select-Object status,reasons,lower,upper
```

Для JSON заменить feed.csv на feed.json и format в mapping. При ошибке входа CLI
возвращает только безопасный ERROR/INVALID_INPUT_OR_PERMISSION и exit 2. В этом
случае market в результате отсутствует; сначала исправить данные/допуск, не
подставлять числа вручную в результат.

Непустые принятые offers не гарантируют пригодный рынок: observed_median и
market_price раздельны. При 1–2 записах insufficient, 3–9 low; пороги полного
пилота не выполнены. Пустая выборка даёт null, старые записи — STALE/null,
ошибочные записи — rejected_import_records/PARTIAL_COLLECTION/null.

## 5. Стоимость после диагностики

Без --diagnostics рынок можно рассмотреть отдельно; рекомендация будет BLOCKED.
Для расчёта подготовить реальный DiagnosticResult (schema diagnostics): уникальный
snapshot_id, device, measured_at, измеренные checks, подтверждённый condition,
defect_ids и critical_blocks. Полный грейд/корпус пока не требуются, если для них
не настроены факторы/обязательные проверки. Нельзя искусственно поставить PASS.

Повторить import с `--diagnostics private-evidence/prices/diagnostics.json`.
Просмотреть quote.lower_explanation/upper_explanation: база, выбранные и подавленные
уценки, применённые лимиты, сумма до округления и итог. quote.rules_snapshot сохраняет
полную конфигурацию. При UNKNOWN/NOT_RUN в обязательных checks, блокировках, отсутствии
APPROVED или рынка — нижняя/верхняя рекомендации null.

Это операторский сценарий, а не подтверждённая физическая проверка. В текущем
worktree проверена только автоматическая версия на синтетических временных файлах
внутри tests/test_integration.py. Реальные файлы и разрешение пока не предоставлены.
