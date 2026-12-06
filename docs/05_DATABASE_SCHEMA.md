# База данных и целостность

**Редакция 1.3 • 06.12.2026 • требования к конечному продукту**

> **Порядок реализации v1.3:** сначала планируемый [MVP декабря](36_MVP_SCOPE.md) и [четыре контрольных рубежа](37_MILESTONES_DECEMBER.md), затем оставшийся объём полного ТЗ. Требования ниже описывают конечный продукт; они не являются обязательством реализовать весь объём к декабрю. Для MVP действуют отдельные [критерии](39_MVP_ACCEPTANCE.md). Никакие неподтверждённые результаты не считаются готовыми. Строгий порядок R1 → R2 → R3 → R4 и ручной допуск к следующему рубежу определены в [плане](37_MILESTONES_DECEMBER.md). R1–R2 — только диагностический стенд разработки, без рабочего сервера, PostgreSQL и производственной приёмки. Сервер и БД реализуются в R3; полноценные интерфейсы — в R4.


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
