# R2-ARCH-01 — фактические результаты release-bootstrap

Обновлено 09.12.2026. **REVIEW; итоговая приёмка Pixel 8 NOT_RUN.**
Ильгар разрешил реализацию и установку/удаление двух собственных APK на тестовом
Redmi. Pixel 8 Android 16 сейчас недоступен; владелец выбрал продолжить на Redmi.
R1 не принят заказчиком, MVP-02 BLOCKED; R2-CORE-01/UI/R3/R4 не начаты.

## Что реализовано

- Отдельный release-пакет `org.androidinspection.diagnostics.release`, APK 0.2.0,
  min26/target35, debuggable=false. Debug-пакет/команды R1 сохранены.
- ContentProvider с проверкой реального Binder UID и подписи одноразового challenge.
  RSA/SHA256, domain separation, строгий bootstrap v1, TTL до 60s по monotonic clock,
  ограниченный stdin frame/pipe, только память APK. Shell UID без ключа недостаточен.
- Прежний mutually authenticated USB 1.1.0, согласие, battery.basic, loopback/reverse,
  собственный сертификат проверяется до установки и при удалении извлечённого APK.
- Release CLI, owner-only локальная development identity, сборка, отдельный probe UID,
  аппаратные security/roundtrip harness, приватные receipts без токенов/показаний.
- [ADR-013](../../../33_ARCHITECTURE_DECISIONS.md#adr-013--release-bootstrap-эксперимент)
  описывает доверие, версии, состояния и ограничения; [команды](../../../../README.md#signed-release--r2-arch-01).

## Реальные аппараты и артефакты

| Параметр | Факт |
| --- | --- |
| Телефон | Redmi M2101K6G / sweet_global, Android 13 / API 33 |
| Pixel 8 Android 16 | NOT_RUN; отсутствует по ответу владельца |
| Development certificate SHA-256 | a2f1a50a86d8207c65d560f434e224a7b6fa5284730f93f987a9fcc039edb3ed |
| Release APK ранних roundtrip | 65b86e13a6c47056e6c92d149be585cbfcae22abb275162c83b8ec0d5139e1c1 |
| Итоговая пересборка release APK | 6e000f3dfb0982fe2a4575e5c08304f4d65d430501bc29ba067dba60eeee4274 |
| Подпись probe | Другая development debug identity R1, probe release debuggable=false |
| Версии среды | Python 3.13.14; ADB 35.0.2; JBR 21.0.4; SDK/target35/build-tools35.0.1; Gradle8.9/AGP8.7.3/Kotlin2.2.10 |

Ключ/пароль находятся вне Git, APK и wheel. Проверен owner-only ACL локального
каталога. В просмотренных собственных текстовых build/cache-артефактах совпадений
с signing password не было. Это ограниченный аудит, не осмотр чужих файлов/логов.
Телефонное время источника не считается независимо проверенными часами ПК.
Имена/serial клиента, token, signed payload, подпись bootstrap, HMAC proof не сохранены.

## Матрица аппаратных проверок

| Обязательный сценарий | Redmi | Pixel 8 / итоговая приёмка |
| --- | --- | --- |
| Signed non-debuggable, без зависимости run-as | PASS; run-as недоступен, реальные roundtrip работают | NOT_RUN |
| Обычный посторонний UID | PASS: challenge/status/read/write SecurityException; другой APK и сертификат | NOT_RUN |
| Shell без ключа / подмена session | PASS: forged signature и изменённый payload REJECTED | NOT_RUN |
| Истёкший bootstrap / pending TTL | PASS: 100ms просроченный запрос REJECTED, 12s pending EXPIRED | NOT_RUN |
| Replay pending / старого процесса | PASS: pending не заменяется; предыдущий challenge отвергнут | NOT_RUN |
| Replay использованной завершённой сессии | PASS: CLOSED остаётся CLOSED после повторной записи, вторых измерений нет | NOT_RUN |
| Реальная батарея / повтор | Три COMPLETE, разные session/sample, по семь Android API результатов; третий — итоговый APK, cleanup COMPLETE | NOT_RUN |
| Stop / отказ без согласия | PASS: CONSENT_DENIED, 0 результатов, cleanup COMPLETE | NOT_RUN |
| Уход в фон | PASS: CONNECTION_LOST/INTERRUPTED, 0 результатов, cleanup COMPLETE | NOT_RUN |
| Таймаут без согласия | PASS: PHASE_TIMEOUT, 0 результатов, cleanup COMPLETE | NOT_RUN |
| USB loss / возврат / cleanup | PASS: INTERRUPTED/CONNECTION_LOST, 0 результатов, cleanup PENDING; после возврата того же телефона cleanup COMPLETE | NOT_RUN |
| Выбранный transport | Все операции адресованы выбранному transport и проверяют идентичность; физическая пара NOT_RUN | NOT_RUN |
| Секреты | PASS в ограниченном наблюдении своих argv/outputs и PID-log APK; raw logs не сохранены | NOT_RUN |
| Ошибочный package/cert/формат | Отказы в автоматике, {} и read denied также физически; чужие пакеты не удалялись | NOT_RUN |

Эти PASS относятся к конкретным сценариям, не к здоровью телефона. Реальные показания:
первый цикл 98%, 35.9°C, 4473mV; второй 98%, 36.5°C, 4471mV; charging/ac/present/Li-poly
возвращены Android API. Значение ac сохранено как пришло от Android, не переименовано
в usb по факту наличия кабеля. [Первый цикл](redmi-success-01.json),
[установленный wheel / повтор и аудит](redmi-success-02-installed-wheel.json),
[14 bootstrap checks](redmi-bootstrap-negatives.json), [Stop](redmi-stop.json),
[фон](redmi-background.json), [таймаут без согласия](redmi-consent-timeout-attempt.json),
[полный цикл итогового APK](redmi-success-03-final-apk.json).

[USB loss](redmi-usb-loss.json) и [адресная очистка после возврата](redmi-usb-recovery-cleanup.json):
оператор подтвердил немедленное сообщение о потере связи на телефоне. Диагностика
после возврата кабеля не возобновлялась. [Итоговый снимок очистки](final-cleanup.json):
оба APK отсутствуют, mappings/receipts/locks равны нулю.

Первый вариант без framing с коротким тестовым окном не подтвердил valid pending/
replay; не выдавался за успех. Добавлены bounded frame и отдельный срок 12s в
TTL-проверке; итоговый аппаратный прогон 14/14. Несколько установок ОС отклонила
INSTALL_FAILED_USER_RESTRICTED, когда короткий prompt был пропущен. Защитные настройки
не менялись. В последних отказах окно вообще не появлялось по наблюдению владельца;
причина этого ограничения ОС не установлена. После очередного явного предложения
владельца переподключить кабель установка для таймаута прошла штатно. Не все отказы
объясняются пропущенным prompt, и это не отказ ContentProvider.
После каждого отказа проверенные собственные пакеты удалены/отсутствуют.

Матрица агрегирует отдельные явно записанные запуски: 14 bootstrap checks и первые
два измерительных цикла на APK 65b86e…; после окончательной пересборки APK 6e000f…
проверены полный положительный цикл, фон, таймаут без согласия, USB loss/cleanup.
Не заявляется, что вся матрица заново повторена на каждом hash. Pixel-приёмка должна
выполняться на одной зафиксированной финальной сборке без пересборки между сценариями.

## Автоматические проверки

- До изменений: 338 Python PASS. После реализации: **373 Python PASS**, включая
  старые контракты/ADB/session и новые policy, strict bootstrap, consent CLI,
  receipt/device/certificate/lock tampering. Общие Python/Kotlin security fixtures.
- Debug Kotlin/JVM **107**, release JVM **11**, без failures. Debug/release/probe
  APK и Android lint собраны успешно; существующий debug-путь остаётся работоспособен
  по регрессии. Суммарно 118 JVM tests; fixtures не являются физическими показаниями.
- Ruff check/format, wheel build, pip check проходят. Wheel установлен локально
  `--no-deps --force-reinstall`; второй roundtrip использовал именно его.
- Android lint: 0 errors; debug 6 / release 3 / probe 3 warnings. Release предупреждает
  об intentional exported provider (защита Binder+подпись проверена отдельно), backup
  rules и отсутствующей иконке технического APK. Не скрывались suppress/baseline.
- Wheel и установленный пакет побайтно совпадают с текущими Python/Java исходниками.
  Проверены 67 Markdown / 355 относительных ссылок и anchors, ошибок нет;
  git diff --check exit 0, evidence JSON валидны, итоговая очистка подтверждена.
  Совпадений signing password в собственных изменённых файлах и просмотренных
  текстовых build/cache-артефактах — 0; секрет не выводился при проверке.

Проверочные скрипты работают с реальными APK/ADB, не встроены в диагностическое ядро.
Сценарий usb/stop/background/timeout не печатает приглашение разрешить измерение;
после прежней противоречивой подсказки один запуск дал полный позитивный цикл
итогового APK, он сохранён именно как позитивный. Случайное согласие в отрицательном
сценарии теперь отменяет проверку до TEST_START. Этим запуском USB loss не закрывался;
его подтверждает отдельный последующий файл, где результатов нет.

## Что остаётся

Обязательный Pixel 8 Android 16: полный цикл и вся отрицательная матрица. Физическая
пара устройств, другие OEM/Android и второй Windows-ПК отдельно NOT_RUN. Приёмку
не заменяют ни тесты, ни успешный Redmi. До DONE метод остаётся предварительным.
Production signing/раздельные Bench credentials, ротация/отзыв согласуются отдельно;
разработческий signing key не является ключом поставки. Нет forensic-гарантии
стирания RAM managed runtime и защиты от DoS доверенным shell. Следующий разрешённый
шаг — завершить только R2-ARCH-01; commit/push/tag не выполнялись.
