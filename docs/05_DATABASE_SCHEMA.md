# База данных и целостность

**Редакция порядка 1.4 • 08.12.2026 • функциональный объём конечного продукта сохранён**

> **Порядок реализации v1.4 (08.12.2026):** полный объём конечного продукта сохранён. По явному решению Ильгара R2 разрешён без отдельного созвона R1; общая демонстрация R1 + R2, согласования с Денисом ещё не было, R1 не принят. В R2 — переиспользуемые PySide6/Compose UI, диагностика, корпус, грейд, локальный расчёт и технический отчёт; MVP-02 BLOCKED и продолжается параллельно с контролем Pixel 8 128 ГБ. CPU/RAM обязательны, GPU/I/O исследуются. Центральный сервер/PostgreSQL/авторизация/серверный каталог и worker — R3, React-кабинет и сквозная интеграция — R4. Временный стенд R2 не является offline-продуктом. Порядок и допуски: [план](37_MILESTONES_DECEMBER.md), [scope](36_MVP_SCOPE.md); код только по выбранной задаче и после подтверждения её плана.


Тематическая выборка из [единого ТЗ](01_FULL_REQUIREMENTS.md). Номера исходных разделов сохранены. При изменении требований синхронизировать оба документа.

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
