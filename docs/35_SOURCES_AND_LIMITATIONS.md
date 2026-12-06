# Источники и ограничения

**Редакция 1.3 • 06.12.2026 • требования к конечному продукту**

> **Порядок реализации v1.3:** сначала планируемый [MVP декабря](36_MVP_SCOPE.md) и [четыре контрольных рубежа](37_MILESTONES_DECEMBER.md), затем оставшийся объём полного ТЗ. Требования ниже описывают конечный продукт; они не являются обязательством реализовать весь объём к декабрю. Для MVP действуют отдельные [критерии](39_MVP_ACCEPTANCE.md). Никакие неподтверждённые результаты не считаются готовыми. Строгий порядок R1 → R2 → R3 → R4 и ручной допуск к следующему рубежу определены в [плане](37_MILESTONES_DECEMBER.md). R1–R2 — только диагностический стенд разработки, без рабочего сервера, PostgreSQL и производственной приёмки. Сервер и БД реализуются в R3; полноценные интерфейсы — в R4.


Тематическая выборка из [единого ТЗ](01_FULL_REQUIREMENTS.md). Номера исходных разделов сохранены. При изменении требований синхронизировать оба документа.

## 47. Источники и техническая база

### 47.1. Материалы заказчика

[R1] «Metrity: как начать работу», ноябрь 2026, 28 стр. Разделы архитектуры (3–4), кабинет и кассы (5–12), USB и APK (13–14), мастер и итог (15–19), каталог и аналитика (20–22), цены и сотрудники (23–24), пилот (25), помощь (26–27). Использованы для функциональной матрицы, не для копирования бренда.

[R2] 19 предоставленных скриншотов Web Control, Desktop Bench v2.43.7 и Android, 05.12.2026. Содержат фактические наблюдаемые экраны каталога, проверки, JSON, настроек, карты корпуса, камеры, тача, дисплея и итогов. Все макеты в ТЗ созданы заново; личные данные из скриншотов не воспроизводятся.

### 47.2. Технические источники (проверены 05.12.2026)

[A1] Android Developers, Android Debug Bridge: https://developer.android.com/tools/adb

[A2] Android Developers, Privacy changes in Android 10; ограничения IMEI/SN: https://developer.android.com/about/versions/10/privacy/changes/

[A3] Android Developers, BatteryManager; свойства, EXTRA_CYCLE_COUNT: https://developer.android.com/reference/android/os/BatteryManager

[A4] Android Developers, AccountManager; видимость аккаунтов: https://developer.android.com/reference/android/accounts/AccountManager

[A5] AOSP, Verified Boot: https://source.android.com/docs/security/features/verifiedboot

[A6] AOSP, Key and ID attestation: https://source.android.com/docs/security/features/keystore/attestation

[A7] AOSP, Obtain system health information / Trade-in Mode: https://source.android.com/docs/core/perf/trade-in-mode

[A8] Android Developers, Thermal API: https://developer.android.com/games/optimize/adpf/thermal

### 47.3. Рыночные источники (кандидаты из согласованного исследования)

[P1] Avito API: https://developers.avito.ru/ — доступ ко всему рынку не подтверждён; публичная копия описания seller API: https://github.com/MissiaL/avito-api/blob/main/references/sections/item.md

[P2] Аврора: https://avrora24.ru/catalog/telefoniya_i_svyaz/mobilnye_telefony/

[P3] Скупка: https://rossiya.kypi-proday.ru/katalog/telefony-i-aksessuary/smartfony/

[P4] Комиссионка: https://comission.net/sotovyie-telefonyi

[P5] Goodcom: https://goodcom.ru/catalog/smartfony-i-kommunikatory/bu-telefony

[P6] Юла: https://youla.ru/ ; условия: https://help.youla.ru/level-2/trebovaniya-k-polzovatelskim-akkauntam-v-servise

[P7] Komissionki.ru: https://komissionki.ru/catalog/telefony/sotovye-telefony/

[P8] Легенда: https://leg3nda24.ru/kupit/

[P9] Пионер: https://pioneer24.ru/catalog/345-smartfony

[P10] airoom: https://moscow.airoom.ru/product-category/ec/

[P11] М.Видео, восстановленные: https://www.mvideo.ru/smartfony-i-svyaz-10/smartfony-761/f/sostoyaniye%3Dvosstanovlenny

[P12] Ozon, восстановленные: https://www.ozon.ru/category/smartfony-vosstanovlennye/

### 47.4. Репозитории для исследования (не одобренные зависимости)

[G1] https://github.com/xailiry/TechBot

[G2] https://github.com/domovoyproj/avito-parser

[G3] https://github.com/logiover/avito-ru-scraper

Ссылки сохранены из предыдущего исследования; повторная проверка лицензий, разрешений и работоспособности относится к этапу 0. Платные ApiAd и Visi из предыдущей редакции исключены из кандидатов. Источники и дата фактической проверки фиксируются в реестре.

## 46. Устранение ошибок и нерешённые зависимости

| Проблема | Действие |
| --- | --- |
| Нет сервера / интернета | Проверить сеть/VPN, статус сервера, повторить; новые операции недоступны |
| Касса отозвана | Руководитель перевыпускает доступ; не использовать чужой логин |
| Телефон не виден | Разблокировать, проверить отладку и диалог доверия, другой кабель/порт, USB-диагностика |
| Samsung / Xiaomi не подключается | Открыть подсказку бренда, изменения только с владельцем; восстановить настройки |
| Установка APK запрещена | Штатное подтверждение, Downloads или QR; ручные проверки при недоступности |
| IMEI / SOH не прочитался | Ручной штатный сценарий либо «не определён» |
| Нет NFC-метки / GPS-сигнала | Повтор в подходящей среде; не считать автоматически исправным |
| Нагрузка остановлена | Прекратить тест, охладить, выяснить причину; не запускать горячее устройство повторно |
| Цена отсутствует / устарела | Проверить источник и очередь, ручное согласование; не использовать фиктивную цену |
| APK не удалился | Ручное удаление с владельцем, отметить незавершённую очистку |

### 46.1. Что остаётся подтвердить на этапе 0

Обязательный бесплатный автоматический источник цен: официальный портал Авито был недоступен при первоначальном исследовании; бесплатный массовый доступ не подтверждён. Каталоги и репозитории — кандидаты, их автоматический сбор и фактические ответы не тестировались. Подтвердить права, нулевую плату, доступность и качество на этапе 0. Если подходящий источник отсутствует, модуль цен не считается готовым; платный резерв запрещён. IMEI/FRP/ROOT/MDM/Bootloader/SOH/циклы зависят от OEM и версии ОС: реестр совместимости и реальные испытания являются обязательной частью поставки. Нагрузочный тест выявляет часть признаков нестабильности, не гарантирует диагностику всех повреждений платы. Точные алгоритмы оригинала неизвестны; выбранные пороги, цены, коэффициенты, профили, оборудование, время и дизайн — проектные решения, подлежащие проверке. Режимы выкупа и займа предусмотрены оба, фактическая бизнес-политика задаётся заказчиком. Название продукта рабочее.
