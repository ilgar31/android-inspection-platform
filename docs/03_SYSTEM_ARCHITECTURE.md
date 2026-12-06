# Архитектура системы

**Редакция 1.3 • 06.12.2026 • требования к конечному продукту**

> **Порядок реализации v1.3:** сначала планируемый [MVP декабря](36_MVP_SCOPE.md) и [четыре контрольных рубежа](37_MILESTONES_DECEMBER.md), затем оставшийся объём полного ТЗ. Требования ниже описывают конечный продукт; они не являются обязательством реализовать весь объём к декабрю. Для MVP действуют отдельные [критерии](39_MVP_ACCEPTANCE.md). Никакие неподтверждённые результаты не считаются готовыми. Строгий порядок R1 → R2 → R3 → R4 и ручной допуск к следующему рубежу определены в [плане](37_MILESTONES_DECEMBER.md). R1–R2 — только диагностический стенд разработки, без рабочего сервера, PostgreSQL и производственной приёмки. Сервер и БД реализуются в R3; полноценные интерфейсы — в R4.


Тематическая выборка из [единого ТЗ](01_FULL_REQUIREMENTS.md). Номера исходных разделов сохранены. При изменении требований синхронизировать оба документа.

## 02. Архитектура и стек

![Рис. 2. Схема компонентов и сетевых связей.](assets/architecture.png)

*Рис. 2. Схема компонентов и сетевых связей.*

### 2.1. Архитектурное решение

Модульный монолит + отдельный worker рыночных цен; три клиентских приложения: веб, Windows, Android. Нет брокера сообщений или микросервисов без доказанной потребности. Сервер — единственный источник истины для справочников, оценок, заявок, прав и истории. Bench локально управляет USB и APK, но не имеет доступа к БД. APK общается с Bench по ADB reverse и не подключается к центральному API. Тестовые сообщения валидируются по версии схемы и сессии. WebSocket передаёт уведомления о статусах и новых заявках, REST — команды и данные.

| Слой | Выбранная технология |
| --- | --- |
| Backend | Python 3.12+, FastAPI, Pydantic, SQLAlchemy 2, Alembic |
| База и задачи | PostgreSQL, pg_trgm; отдельный Python worker, очередь задач в БД |
| Web | React, TypeScript, Vite, Tailwind CSS, shadcn/ui, TanStack Query, Recharts |
| Windows | Python, PySide6 (Qt), PyInstaller, подписанный установщик, Android platform-tools |
| Android | Kotlin, Jetpack Compose, Android SDK, CameraX/Camera2, ZXing, OpenGL ES; NDK только при необходимости |
| Отчётность | ReportLab (PDF), openpyxl (XLSX), CSV, JSON Schema |
| Инфраструктура | Docker Compose, Nginx, HTTPS, Linux, WireGuard при удалённых филиалах |
| Тесты | Pytest, Playwright, Android JUnit/instrumentation, Windows smoke tests |

Версии библиотек фиксируются lock-файлами после проверки совместимости и лицензий; компоненты Android/ADB и scrcpy включаются только при соблюдении условий распространения. Нет обязательной зависимости от SaaS, платных API диагностики и облачного хранилища разработчика.

## 03. Сервер, сеть и онлайн-режим

### 3.1. Развёртывание

Сервер размещается на выделенном мини-ПК, сервере или VM заказчика. Минимальный ориентир для тестового запуска: 2 ядра, 4 ГБ RAM, SSD 50 ГБ; рабочий ориентир: 4–8 ядер, 8–16 ГБ RAM, SSD 250 ГБ, Linux LTS, проводная сеть. Точный sizing зависит от размера каталога и объёма сбора цен, подтверждается нагрузочными испытаниями. Контейнеры: reverse proxy, web, API, worker, PostgreSQL, backup job. Файлы хранятся в закрытом каталоге с выдачей через API. Отдельные persistent volumes для БД и вложений.

Публикуется HTTPS-порт или доступ через VPN. PostgreSQL и worker не публикуются наружу. Филиалы используют защищённое соединение с сервером; доверенный TLS-сертификат, проверка имени сервера, резервирование DNS/адреса. Административные интерфейсы ограничены сетью и ролями.

### 3.2. Онлайн-only (NET-01)

Работа без соединения с сервером не предусмотрена. Не реализовывать локальный каталог цен, офлайн-авторизацию, очередь автономных заявок, разрешение конфликтов репликации или автономный расчёт. Интернет необходим для удалённых точек и обновления внешних цен. Для запуска новых операций необходимы доступность центрального API и подтверждённая внешняя связь сервера; при отключении интернета работа блокируется даже при доступной локальной сети. Проверка внешней связи выполняется сервером по настраиваемому HTTPS health-check (без передачи данных клиента); временная недоступность одного источника цен при работающем интернете не останавливает всю систему: сервер может выдать последний снимок в пределах правил свежести. Телефону клиента интернет для обычной USB-диагностики не требуется.

| Событие | Поведение |
| --- | --- |
| Первый вход / нет API | Показать «Нет связи с сервером», повторить; проверки и оценки заблокированы |
| Связь пропала до запуска | Заблокировать запуск и отправку; сохранить экран и объяснить причину |
| Связь пропала при тесте | Остановить нагрузку, поставить сессию на паузу; не продолжать новые тесты; показать состояние |
| Связь восстановлена | Повторная авторизация при необходимости; загрузить состояние с сервера; продолжить текущую сессию только с тем же телефоном |
| Телефон отключён | Приостановить тест, сохранить уже подтверждённые сервером результаты; повторное подключение или отмена |
| Неподтверждённая отправка | Повторить запрос с тем же idempotency key; сервер не создаёт дубликат |

Разрешён только кратковременный буфер текущего запроса/измерения в памяти, не автономный режим. При аварийном завершении приложения новый запуск получает сохранённую на сервере сессию. Незавершённое измерение повторяется. Очистка APK и остановка теста остаются доступны даже без сети.

### 3.3. Контроль доступности

API: /health/live, /health/ready; readiness проверяет БД. Heartbeat кассы каждые 30 с, недоступность после 90 с без успешного запроса; значения конфигурируемы. Таймауты запросов 5–15 с по операции, экспоненциальная задержка повторов с ограничением. Все времена в БД UTC, представление в часовом поясе точки.

## 36. Backend, схема данных и ограничения целостности

![Рис. 19. Упрощённая схема связей основных сущностей.](assets/erd.png)

*Рис. 19. Упрощённая схема связей основных сущностей.*

### 36.1. Модули

backend/modules: auth, users, organization, branches, workstations, devices, catalog, market_prices, pricing, diagnostics, test_profiles, defects, valuations, applications, reports, analytics, audit, updates, notifications, admin. worker отвечает за автоматические цены и фоновые отчёты. Внутренние границы: диагностика не изменяет опубликованные правила, оценка читает только версию правил, заявки используют зафиксированный снимок. Весь код в монорепозитории, общие контракты и денежный движок тестируются отдельно.

### 36.2. Основные таблицы (DB-01)

| Группа | Таблицы и ключевые поля |
| --- | --- |
| Организация и доступ | organizations(id, settings), users(id, login, password_hash, status), roles, permissions, user_roles, user_branches, user_sessions |
| Точки и кассы | branches(id, organization_id, code, name, timezone, schedule), workstations(id, branch_id, install_key, state, last_seen), workstation_credentials, workstation_heartbeats |
| Каталог | brands, device_models(brand_id, name, code), model_variants(model_id, storage_gb, ram_gb, region), model_aliases, model_specifications(source, version) |
| Устройства | devices(id, variant_id), device_identifiers(device_id, type, value_encrypted, lookup_hash, verified_at) |
| Рыночные данные | market_sources, market_listings(source_id, external_id, variant_id, price, segment, region, fetched_at), listing_price_history, market_price_snapshots(variant_id, region, median, q1, q3, count, computed_at), price_jobs |
| Правила | price_bands, pricing_rules, pricing_rule_versions, defect_types, defect_pricing_rules, grade_rules, diagnostic_test_types, diagnostic_profiles, diagnostic_profile_items |
| Диагностика | customer_visits, inspections(visit_id, device_id, workstation_id, operator_id, state, profile_version), inspection_test_results(inspection_id, test_code, attempt, status, measurements JSONB), inspection_security_checks, inspection_body_defects, stress_samples |
| Оценка и заявки | preliminary_valuations, valuations(inspection_id, price_snapshot_id, rule_version, min_amount, max_amount), applications(valuation_id, status, actual_amount), application_status_history |
| Эксплуатация | files, audit_logs, app_releases, system_settings, idempotency_keys, notifications |

UUID PK; FK с ограничениями, уникальные коды/логины, индекс по (branch_id, created_at), вариант+регион+дата для цен, GIN для алиасов/поиска. UTC timestamps, Decimal/Numeric для денежных сумм. Уникальность результата inspection+test_code+attempt; уникальность заявки по idempotency key; повтор запроса не повторяет бизнес-операцию. Архивирование вместо каскадного удаления истории; чувствительные поля шифруются. Миграции reversible там, где безопасно; backup перед необратимой миграцией.
