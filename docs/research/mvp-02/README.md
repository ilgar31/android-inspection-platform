# Повтор MVP-02

Основной результат — [отчёт BLOCKED](REPORT.md). Подтверждённого живого ценового
адаптера нет. Аудит проверяет доступность политик; его exit 0 не означает получение цен.
Используются существующая проектная .venv и закреплённые зависимости. Установок нет.

Из корня репозитория, PowerShell:

```powershell
.\.venv\Scripts\python.exe -m research.market_sources sources
.\.venv\Scripts\python.exe -m research.market_sources audit --out .cache/mvp-02/run-new/audit.json
.\.venv\Scripts\python.exe -m research.market_sources report --audit .cache/mvp-02/run-new/audit.json --out .cache/mvp-02/run-new/report
```

Выберите новый `run-new` для каждого прогона: существующие evidence не перезаписываются.
Для одного источника добавьте `--source legenda` к `audit`. Полный прогон имеет
11 источников, максимум 15 запросов при текущем реестре. Перед повтором ознакомьтесь
с сохранёнными ограничениями. Команды не открывают карточки и не получают цены.
При сетевой ошибке повтор того же запроса в текущем запуске отсутствует.

```powershell
.\.venv\Scripts\python.exe -m research.market_sources collect --source avrora
$LASTEXITCODE
```

Ожидается JSON `BLOCKED / SOURCE_NOT_ENABLED`, exit **2**, без сети. Смена статуса
источника в файле сама по себе не подключает сборщик. Сначала документированный
бесплатный допуск и реализация проверенного адаптера в пределах задачи.

Воспроизведение сохранённого отчёта без сети:

```powershell
.\.venv\Scripts\python.exe -m research.market_sources report --audit docs/research/mvp-02/runs/2026-12-08-01/audit.json --out .cache/mvp-02/replay-new
```

Проверки:

```powershell
.\.venv\Scripts\python.exe -m pytest research/market_sources/tests -q
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m ruff format --check .
.\scripts\check.ps1 -PythonOnly
```

Полная регрессия с существующим Android SDK/JDK:

```powershell
.\scripts\check.ps1 -JdkPath 'C:\Program Files\Android\Android Studio\jbr' -SdkPath "$env:LOCALAPPDATA\Android\Sdk"
```

Она собирает APK и выполняет JVM-тесты/lint; не устанавливает APK и не обращается
к телефону. Тесты рынка не выполняют сетевых запросов, все тестовые цены синтетические.
50 запросов в `research/market_sources/config/variants.json` — не 50 собранных выборок.
Результаты реального аудита и данные тестов хранятся отдельно. Пустая CSV-ячейка
метрики означает null. Ошибка доступа не означает ноль предложений или цену 0 ₽.

## Контекст v1.4

R2 разрешён Ильгаром 08.12.2026 без отдельного показа R1. Этот инструмент и
сохранённые прогоны — факты MVP-02, не готовый R2-PRICE-01. Исследование продолжается
параллельно диагностике с контролем Pixel 8 128 ГБ; настоящий автоматический канал
не подтверждён, ручной импорт — резерв и не заменяет его. Сервер/БД не создаются.
