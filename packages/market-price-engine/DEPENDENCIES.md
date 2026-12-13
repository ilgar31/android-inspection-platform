# Зависимости отдельного пакета

Новых сторонних библиотек нет. Прямая зависимость — Pydantic 2.12.5 (MIT),
уже зафиксированный в проекте. HTTP/TLS/DNS, XML, CSV, JSON и Decimal — stdlib Python.
Чужие парсеры и код площадок не использованы. Нет Qt, desktop_bench, Android,
SQLAlchemy, FastAPI или драйверов БД.

`requirements-runtime.lock` повторяет версии и SHA-256 пяти runtime-wheel из
корневого `requirements-dev.lock`. Проверенная платформа: Windows x64 / CPython 3.13.
Заявлен Python >=3.12; отдельный прогон Python 3.12 и другие ОС не выполнялись.

| Runtime | Версия | Лицензия из существующего wheel |
| --- | --- | --- |
| pydantic | 2.12.5 | MIT |
| pydantic_core | 2.41.5 | MIT |
| annotated-types | 0.8.0 | MIT |
| typing_extensions | 4.16.0 | PSF-2.0 |
| typing-inspection | 0.4.5 | MIT |

Сборка: setuptools 80.9.0, wheel 0.45.1, build 1.3.0.
Тесты: существующие pytest 9.0.2, jsonschema 4.25.1; Ruff 0.14.10.
Установки только в локальный проверочный venv; окружение соседнего checkout не изменяется.
