# Зависимости стенда R1

Зафиксировано 07.12.2026. Только локальный стенд R1. Глобальные пакеты и драйверы не устанавливались.

Дополнение MVP-04: новых сторонних зависимостей нет. Python использует стандартные
socket/select/struct/hmac/hashlib/secrets и существующие Pydantic/jsonschema;
Kotlin — java.net, javax.crypto и существующую kotlinx.serialization. APK 0.2.0
собран тем же toolchain. SDK apksigner/aapt2 проверяют только наш APK и сертификат.
Существующий сертификат debug-сборки закреплён публичным SHA-256
`8f33a43a98e65a0d59561a1f8543601410df685b979775eff295330b7ba054c8` в
`desktop_bench/android_bridge/signer.sha256`. Приватный ключ не копировался в
репозиторий. Прототип debuggable/run-as не является release-поставкой; другая
подпись автоматически не принимается. Сборка не меняет Android SDK/драйверы.

Дополнение MVP-03: новых Python/Maven-зависимостей нет. Используются subprocess,
threading, socket, json и другие стандартные библиотеки Python, существующие
Pydantic/jsonschema. Для реального чтения применён ранее установленный SDK ADB
35.0.2-12147458 (protocol 1.0.41), Windows PnP — штатный PowerShell/CIM.
Platform Tools/драйверы в проект не копируются и не распространяются. Документация
команд: [ADB](https://developer.android.com/tools/adb); семантика источника батареи
([AOSP BatteryService](https://android.googlesource.com/platform/frameworks/base/+/refs/heads/main/services/core/java/com/android/server/BatteryService.java)):
температура в десятых °C, напряжение в mV. Безопасная проверка версии локального
сервера использует read-only `host:version` из
[описания ADB host services](https://android.googlesource.com/platform/system/adb/+/refs/heads/main/SERVICES.TXT),
без `host:kill`. Исходный код AOSP в проект не копировался.

## Python

`requirements-dev.in` задаёт прямые зависимости; `requirements-dev.lock` фиксирует все 21 wheel с SHA-256 для Windows x64 / CPython 3.13. Локальная установка выполнена с `--require-hashes`. Другие ОС и Python 3.12 этим lock не проверены.

| Пакет | Версия | Лицензия из wheel metadata |
| --- | --- | --- |
| annotated-types | 0.8.0 | MIT |
| attrs | 26.1.0 | MIT |
| build | 1.3.0 | MIT |
| colorama | 0.4.6 | BSD License |
| iniconfig | 2.3.1 | MIT |
| jsonschema | 4.25.1 | MIT |
| jsonschema-specifications | 2025.9.1 | MIT |
| packaging | 26.4 | Apache-2.0 OR BSD-2-Clause |
| pluggy | 1.7.0 | MIT |
| pydantic | 2.12.5 | MIT |
| pydantic_core | 2.41.5 | MIT |
| Pygments | 2.21.0 | BSD-2-Clause |
| pyproject_hooks | 1.3.3 | MIT |
| pytest | 9.0.2 | MIT |
| referencing | 0.37.0 | MIT |
| rpds-py | 2026.9.1 | MIT |
| ruff | 0.14.10 | MIT License |
| setuptools | 80.9.0 | MIT |
| typing_extensions | 4.16.0 | PSF-2.0 |
| typing-inspection | 0.4.5 | MIT |
| wheel | 0.45.1 | MIT License |

Полные тексты лицензий поставляются в `*.dist-info/licenses` / `LICENSE` установленных дистрибутивов. Python — PSF; установщик Python не распространяется в проекте.

Обновление lock: загрузить `pip download --only-binary=:all: -r requirements-dev.in --dest <пустой-каталог>` и вызвать `python scripts/lock-python.py <каталог>`. Проверить новые транзитивные версии и лицензии. Для воспроизведения текущего lock обновление не требуется.

## Android / сборочные инструменты

| Компонент | Версия | Лицензия / условия |
| --- | --- | --- |
| Gradle / wrapper | 8.9 | Apache-2.0 |
| Android Gradle Plugin | 8.7.3 | Apache-2.0 |
| Kotlin / serialization compiler plugin | 2.2.10 | Apache-2.0 |
| kotlinx-serialization-json/core | 1.9.0 | Apache-2.0 |
| Kotlin stdlib | 2.2.10 | Apache-2.0 |
| JetBrains annotations | фиксируется Gradle lock | Apache-2.0 |
| JUnit | 4.13.2 | EPL-1.0 |
| Hamcrest core (JUnit transitive) | 1.3 | BSD-3-Clause |
| Compile/target SDK | API 35 | Android SDK License; не включён в поставку |
| Build Tools | 35.0.1 | Android SDK License; не включены в поставку |
| JBR (локальный JDK) | 21.0.4 | OpenJDK GPL-2.0 с Classpath Exception и third-party notices; не распространяется |

`minSdk=26`; JVM bytecode target 17. Нет NDK, Compose, PySide6, FastAPI, БД или web-зависимостей в каркасе. Единственный Activity не меняет выбранный Kotlin-стек; полноценный мобильный UI не реализуется в MVP-01.

Прямые версии — `gradle/libs.versions.toml`. Разрешённые транзитивные версии — `app/gradle.lockfile`; SHA-256 артефактов и POM — `gradle/verification-metadata.xml`. Повторная чистая сборка выполнена без перезаписи lock/verification metadata. Maven/Gradle-артефакты остаются в локальном кэше. SHA-256, полученные при первичном разрешении, фиксируют артефакты для повторных сборок, но сами по себе не являются независимой проверкой издателя.

[Реестр Maven-компонентов](DEPENDENCIES_ANDROID.csv) содержит 269 записей из verification metadata, включая сборочные инструменты. Лицензии извлечены из кэшированных POM; у 55 записей нет прямого license-тега (возможна наследуемая лицензия), они явно отмечены REVIEW. Это инвентаризация метаданных, не завершённый аудит прав на распространение. Лицензии прямых runtime/test-зависимостей перечислены выше; inherited notices необходимо проверить перед поставкой.

Wrapper взят из официального тега [Gradle v8.9.0](https://github.com/gradle/gradle/tree/v8.9.0); JAR сверён с [официальной SHA-256](https://services.gradle.org/distributions/gradle-8.9-wrapper.jar.sha256): `498495120a03b9a6ab5d155f5de3c8f0d986a449153702fb80fc80e134484f17`. SHA-256 ZIP записана в wrapper properties: `d725d707bfabd4dfdc958c624003b3c80accc03f7037b5122c4b1d0ef15cecab`.

Матрицы выбора связки: [AGP 8.7](https://developer.android.com/build/releases/agp-8-7-0-release-notes), [Kotlin Gradle compatibility](https://kotlinlang.org/docs/gradle-configure-project.html). Проверка на данном ПК подтверждается журналом сборки, не универсальной совместимостью Android 8–16+.

Перед распространением APK/дистрибутива требуется собрать third-party notices из закреплённых артефактов, подтвердить условия Android SDK и отдельно согласовать ключ подписи. Текущий результат — debug-сборка для разработки, не поставка заказчику.

## План v1.4 — без установок в документационной задаче

PySide6/Compose и библиотеки будущих тестов добавляются только соответствующей
кодовой задачей с проверкой совместимости/лицензий и закреплением версий/хешей.
Текущий программный состав/lock-файлы не изменены, GUI пока отсутствует.
Release-bootstrap сначала отдельный физический эксперимент; стабильный ключ
под контролем Ильгара вне Git. ContentProvider не объявлен выбранным методом.

## R2-ARCH-01 — разработческий release-эксперимент, 08–09.12.2026

Добавлены модули release-experiment и bootstrap-probe с отдельными Gradle locks.
Новых Maven/Python runtime-компонентов нет: версии/verification metadata прежние.
PKCS12/RSA-подпись выполняется штатным JDK 21 (BootstrapSigner.java включён в wheel),
проверка в APK — Android/JCA. JDK/SDK остаются локальными средствами разработки,
не включаются в поставку. Прежние лицензии/инвентаризация действуют. Release-ключ —
DEVELOPMENT ONLY, вне Git/APK/wheel, owner-only Windows ACL. Production signing и
раздельные Bench credentials отдельно согласуются по
[ADR-013](33_ARCHITECTURE_DECISIONS.md#adr-013--release-bootstrap-эксперимент).

## Windows GUI R2-UI-01

Новые optional GUI dependencies, hashes, используемые модули и условия будущей
коммерческой поставки: [DEPENDENCIES_GUI.md](DEPENDENCIES_GUI.md).
