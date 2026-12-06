# Android Inspection Platform — документация v1.3

Внутренняя self-hosted система диагностики и оценки Android-смартфонов для нескольких торговых точек. Комплект предназначен для разработки человеком или AI-агентом; программный код ещё не реализован.

## Начать здесь

1. Открыть распакованный корень проекта в Codex локально. Прочитать [START_HERE](START_HERE.md) и [AGENTS.md](AGENTS.md).
2. Источник текущего состояния — [CURRENT_STAGE.md](CURRENT_STAGE.md); порядок — [PLANS.md](PLANS.md) и [четыре рубежа](docs/37_MILESTONES_DECEMBER.md). Все задачи пока TODO, ни один рубеж не принят.
3. Использовать [PROMPTS.md](PROMPTS.md). Работать только с одним текущим рубежом и одной задачей; R1 — APK, USB и характеристики + исследование цен. R2 — диагностика. R3 — сервер, БД, каталог и цена. R4 — интерфейс, интеграция, испытания и исправления.
4. После каждого рубежа демонстрация Денису, запись [протокола](docs/templates/milestone_review.md) и явное разрешение Ильгара на переход. Сроки и оплата не подтверждены. Цель презентации — 20–22 декабря после готовности R4.

**Ключевое уточнение:** никакие платные API, подписки или базы объявлений не допускаются. Бесплатный автоматический доступ к кандидатам ещё не подтверждён. Это исследовательская зависимость, а не реализованная интеграция. Система не работает офлайн; iPhone, ноутбуки/ПК и учётные интеграции исключены.

## Индекс документов

| Файл | Назначение |
| --- | --- |
| [00_PROJECT_OVERVIEW.md](docs/00_PROJECT_OVERVIEW.md) | Обзор и границы проекта |
| [01_FULL_REQUIREMENTS.md](docs/01_FULL_REQUIREMENTS.md) | Полное техническое задание |
| [02_FUNCTIONAL_PARITY_MATRIX.md](docs/02_FUNCTIONAL_PARITY_MATRIX.md) | Матрица соответствия референсу |
| [03_SYSTEM_ARCHITECTURE.md](docs/03_SYSTEM_ARCHITECTURE.md) | Архитектура системы |
| [04_TECH_STACK.md](docs/04_TECH_STACK.md) | Технологический стек |
| [05_DATABASE_SCHEMA.md](docs/05_DATABASE_SCHEMA.md) | База данных и целостность |
| [06_API_SPECIFICATION.md](docs/06_API_SPECIFICATION.md) | API и контракты |
| [07_UI_UX_DESIGN_SYSTEM.md](docs/07_UI_UX_DESIGN_SYSTEM.md) | Дизайн-система и макеты |
| [08_WEB_CONTROL.md](docs/08_WEB_CONTROL.md) | Веб-кабинет |
| [09_DESKTOP_BENCH.md](docs/09_DESKTOP_BENCH.md) | Windows-приложение |
| [10_ANDROID_APPLICATION.md](docs/10_ANDROID_APPLICATION.md) | Мобильное приложение |
| [11_ADB_USB_INTEGRATION.md](docs/11_ADB_USB_INTEGRATION.md) | USB, драйверы и ADB |
| [12_DIAGNOSTIC_ALGORITHMS.md](docs/12_DIAGNOSTIC_ALGORITHMS.md) | Диагностические алгоритмы |
| [13_DEVICE_SECURITY_CHECKS.md](docs/13_DEVICE_SECURITY_CHECKS.md) | Блокировки и признаки подлинности |
| [14_BODY_DEFECTS.md](docs/14_BODY_DEFECTS.md) | Карта дефектов корпуса |
| [15_DEVICE_CATALOG.md](docs/15_DEVICE_CATALOG.md) | Каталог моделей |
| [16_MARKET_PRICE_ENGINE.md](docs/16_MARKET_PRICE_ENGINE.md) | Бесплатный механизм рыночных цен |
| [17_PRICING_AND_GRADING.md](docs/17_PRICING_AND_GRADING.md) | Ценообразование и грейдинг |
| [18_APPLICATIONS_AND_REPORTS.md](docs/18_APPLICATIONS_AND_REPORTS.md) | Заявки и отчётность |
| [19_ROLES_AND_PERMISSIONS.md](docs/19_ROLES_AND_PERMISSIONS.md) | Роли и рабочие места |
| [20_ONLINE_CONNECTIVITY.md](docs/20_ONLINE_CONNECTIVITY.md) | Онлайн-режим и восстановление связи |
| [21_SECURITY_AND_PRIVACY.md](docs/21_SECURITY_AND_PRIVACY.md) | Безопасность и конфиденциальность |
| [22_DEPLOYMENT.md](docs/22_DEPLOYMENT.md) | Развёртывание и эксплуатация |
| [23_TESTING_AND_ACCEPTANCE.md](docs/23_TESTING_AND_ACCEPTANCE.md) | Тестирование и приёмка |
| [24_DEVELOPMENT_ROADMAP.md](docs/24_DEVELOPMENT_ROADMAP.md) | План разработки |
| [25_OWNER_MANUAL.md](docs/25_OWNER_MANUAL.md) | Проект инструкции владельца |
| [26_OPERATOR_MANUAL.md](docs/26_OPERATOR_MANUAL.md) | Проект инструкции приёмщика |
| [27_ADMIN_MANUAL.md](docs/27_ADMIN_MANUAL.md) | Проект инструкции администратора |
| [28_TROUBLESHOOTING.md](docs/28_TROUBLESHOOTING.md) | Устранение ошибок |
| [29_ANDROID_COMPATIBILITY.md](docs/29_ANDROID_COMPATIBILITY.md) | Совместимость Android |
| [30_STRESS_TESTS.md](docs/30_STRESS_TESTS.md) | Нагрузочная диагностика |
| [35_SOURCES_AND_LIMITATIONS.md](docs/35_SOURCES_AND_LIMITATIONS.md) | Источники и ограничения |
| [31_MARKET_SOURCE_POC.md](docs/31_MARKET_SOURCE_POC.md) | R1. Исследование бесплатного автоматического сбора цен |
| [32_IMPLEMENTATION_BACKLOG.md](docs/32_IMPLEMENTATION_BACKLOG.md) | Backlog разработки |
| [33_ARCHITECTURE_DECISIONS.md](docs/33_ARCHITECTURE_DECISIONS.md) | Журнал архитектурных решений (ADR) |
| [34_RELEASE_CHECKLIST.md](docs/34_RELEASE_CHECKLIST.md) | Контроль выпуска и передачи заказчику |

| [36_MVP_SCOPE.md](docs/36_MVP_SCOPE.md) | Границы первого релиза и отложенные функции |
| [37_MILESTONES_DECEMBER.md](docs/37_MILESTONES_DECEMBER.md) | Четыре рубежа и демонстрации |
| [38_MVP_BACKLOG.md](docs/38_MVP_BACKLOG.md) | Исполнимые задачи MVP по рубежам |
| [39_MVP_ACCEPTANCE.md](docs/39_MVP_ACCEPTANCE.md) | Проверки и сценарий презентации |
| [40_COMMUNICATION_AND_CHANGE_CONTROL.md](docs/40_COMMUNICATION_AND_CHANGE_CONTROL.md) | Коммуникация, эскалация и согласование изменений |

## Управление разработкой

- [PLANS.md](PLANS.md) — канонический порядок этапов и ссылки на их задания.
- [CURRENT_STAGE.md](CURRENT_STAGE.md) — состояние задач и ручной шлюз.
- [PROMPTS.md](PROMPTS.md) — готовые запросы для Codex.
- [docs/stages/](docs/stages/) — четыре рабочих задания с проверками и границами.
- [docs/progress/BUILD_LOG.md](docs/progress/BUILD_LOG.md) — журнал проверяемых результатов.
- [docs/41_DOCUMENTATION_AUDIT.md](docs/41_DOCUMENTATION_AUDIT.md) — изменения и открытые вопросы редакции.

## Дополнительные материалы

- `docs/assets/` — 19 схем, графиков и макетов из ТЗ. Статические иллюстрации; не скриншоты готовой системы.
- `docs/templates/market_sources.csv` — реестр источников и допусков.
- `docs/templates/poc_result.md` — протокол эксперимента.
- `docs/templates/android_compatibility.csv` — реестр тестов по устройствам.
- `docs/templates/acceptance_results.csv` — 24 приёмочных сценария, все NOT_RUN.
- [CHANGELOG.md](CHANGELOG.md) — изменения требований.

[Протокол рубежа](docs/templates/milestone_review.md) — шаблон для созвонов.

Полное ТЗ — каноническая спецификация конечного продукта, тематические файлы воспроизводят его разделы. Дополнительные документы уточняют порядок реализации и проверки, не заменяя требования. При изменениях обновлять все копии. Номера исходных разделов сохранены. Проектные численные пороги и рабочие названия не означают, что они подтверждены на оборудовании.
