# GUI dependencies — R2-UI-01

10.12.2026. Только проектная .venv, Windows x64 / CPython3.13.

PySide6-Essentials==6.12.1 и shiboken6==6.12.1: точные SHA256 в
[requirements-gui.lock](../requirements-gui.lock). Используются QtCore/QtGui/QtWidgets,
QtSvg/QtTest. Qt Charts/WebEngine/Addons не требуются. Метаданные установленных wheels
и фактически найденные notice-файлы — [dependencies.json](progress/evidence/r2-ui-01/dependencies.json).
В этих wheels найден только LicenseRef-Qt-Commercial.txt, metadata указывает LGPL/GPL.
Это не полный комплект notices для поставки: тексты LGPL/GPL, Qt и third-party notices
необходимо отдельно собрать и проверить перед распространением. Developer bundle не поставляется.

## Коммерческая поставка

Qt/PySide допускают LGPLv3-вариант, это не означает отсутствие обязательств.
Использовать проверенный состав модулей, динамические библиотеки; сохранить copyright,
LGPL/GPL и third-party notices, обеспечить соответствующие исходники библиотек и
изменений согласно условиям лицензий, возможность замены/relink библиотеки и
не запрещать допустимую отладку этих изменений в условиях поставки. Не включать
GPL-only модули без отдельного решения. Упаковка/полный аудит дистрибутива — R4.

Источники: [Qt LGPL](https://doc.qt.io/qt-6/lgpl.html),
[Qt for Python licenses](https://doc.qt.io/qtforpython-6/licenses.html),
[официальный Essentials](https://pypi.org/project/PySide6-Essentials/6.12.1/),
[Shiboken](https://pypi.org/project/shiboken6/6.12.1/).

## Runtime проверки APK

В текущем окружении scripts/prepare-gui-runtime.ps1 подготовил в .venv/inspection-runtime
локальную копию существующего JBR и aapt2/apksigner из Android SDK. JBR уже runtime
image без jmods; первая попытка jlink не подошла, использована готовая runtime image
с vendor legal notices. Ключи/пароли не копируются. Глобальный PATH/SDK/драйверы и
настройки защиты не меняются. Для обычного открытия GUI и ADB-сканирования runtime
не требуется; для проверки подписи, install/uninstall и bootstrap он необходим.
Подготовленная .venv не требует отдельно установленного SDK/JDK для этих операций.
Это локальный developer bundle, не готовый дистрибутив: перед его распространением
проверить условия JBR/OpenJDK (GPL+Classpath exception и third-party notices),
Android SDK/build-tools и предоставить необходимые лицензии/исходники. В Git бинарников нет.

Шрифт Segoe UI загружается из установленной Windows, не копируется и не распространяется.
SVG-иконки созданы в исходниках проекта. Отдельных пакетов иконок/шрифтов не добавлено.
