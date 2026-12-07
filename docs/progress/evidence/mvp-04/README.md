# MVP-04 — Pixel 8 / Android 16, 07.12.2026

Реальное устройство владельца, APK package `org.androidinspection.diagnostics`,
versionName 0.2.0, protocol 1.1.0. Ильгар подготовил телефон, подтвердил установку в
рамках плана и нажимал кнопки на телефоне. Серийные номера, токены, подписи handshake,
личные данные, raw dumps и cleanup receipts сюда не сохранены. APK-хеш есть в каждом
отчёте; результаты помечены android_api, а не ADB. JSON timestamps — UTC.

| Evidence | Фактический результат |
| --- | --- |
| pixel8-roundtrip-1.json | Первое реальное измерение, 7 полей MEASURED, COMPLETE / cleanup COMPLETE |
| pixel8-roundtrip-2.json | Повторный цикл, новые session/sample IDs, COMPLETE / cleanup COMPLETE |
| pixel8-cancel.json | Владелец нажал «Стоп», ERROR / CONSENT_DENIED, результатов нет, cleanup COMPLETE |
| pixel8-usb-loss.json | Кабель отключён при ожидании согласия, INTERRUPTED / DEVICE_NOT_FOUND, cleanup PENDING |
| pixel8-usb-recovery-cleanup.json | После подключения и RSA: пакет отсутствует, reverse=0, receipt=0, lock=0 |
| pixel8-final-installed-cli.json | Итоговый wheel вне исходников + итоговый APK, CLI exit 0, 7 результатов, COMPLETE / cleanup COMPLETE |

При потере USB владелец подтвердил экран «Связь потеряна или подключение отклонено.
Повторите сессию на ПК». На восстановлении измерение не перезапускалось: выполнена
только адресная очистка. Последний положительный цикл подтвердил полную работу
финальной сборки после всех изменений проверки контракта.

Неверный сертификат, чужая сессия, повтор секрета, framing/ACK/timeout и ошибки
установки проверены автоматическими сценариями, а не искусственными изменениями
защиты на телефоне. Второй телефон для нового APK-протокола и другие OEM здесь не
испытывались; физическая проверка MVP-03 на втором Android отдельно подтверждена
Ильгаром. Успех Pixel не означает универсальную совместимость.
