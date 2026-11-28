# Production и обновление сайта

## Действующий сервер REG.RU

Проверено по SSH и публичному HTTP **28 ноября 2026 года**.

- Сайт: https://xn--80aafbeghwdm3cxacme.xn--p1ai/ — аквагидросервис.рф.
- REG.RU, IP 31.31.196.9, ISPmanager, пользователь SSH/SFTP u3568610.
- Базовый каталог: /var/www/u3568610/data/apps/akvagidroservice.
- Код: app; окружение: venv; загрузки/статика: public/media и public/static.
- Public document root: /var/www/u3568610/data/www/xn--80aafbeghwdm3cxacme.xn--p1ai.
- Passenger 6.2.0, Python 3.12.13, Django 5.2.19, MySQL 8.0.25, mysqlclient 2.2.7.
- В document root static/media — ссылки на стабильные публичные каталоги; app/staticfiles и app/media также указывают на них.
- Секреты: app/.env с режимом 0600; app приватен. Пароли и токены не хранить в Git.
- В этой выкладке .env, MySQL, uploads и venv сохранены. Миграции уже применены, схема не менялась.
- MySQL OPTIONS сохраняют utf8mb4 и STRICT_TRANS_TABLES.
- Для воспроизводимой установки использовать Python 3.12 и requirements-regru.lock.
- Счётчик 112393621, Вебвизор выключен, канал уведомлений MAX. Доставка целей и реального уведомления проверяется отдельно.

passenger_wsgi.py в document root подключает app и site-packages существующего Python 3.12. Не заменять его локальным Django wsgi.py.

## Текущая версия: второй релиз 28 ноября 2026 года

Версия: **seo-followup-20261128-35cce4c87a1f**. Переключение: 28.11.2026, 14:18:31 UTC.

SHA-256 исходного архива: **35cce4c87a1fa3ccd6e9ef0e3d4c18c1559d62632ab92a8fd5047e7c2df8a6ed**.

Резервная копия:

    /var/www/u3568610/data/backups/akvagidroservice/seo-followup-20261128T141504Z

Каталог версии и предыдущий app:

    /var/www/u3568610/data/apps/akvagidroservice/releases/seo-followup-20261128-35cce4c87a1f

Опубликованы: нормализация регистра URL услуг с сохранением query, восстановление токена формы с видимой ошибкой и сохранением ввода, тематические ссылки зимних услуг и согласованные формулировки предварительной/окончательной стоимости. Цены и сведения об исполнителе не выдумывались.

Проверки: 241 Django-тест, 13 JavaScript, 19 проверок релизов; 32 staging HTTP-проверки на реальном MySQL. Сценарии истечения токена и раннего повтора проверены в откатываемой транзакции с заглушкой уведомлений. База, .env, media и схема сохранены. Собрана новая статика, старые hashed assets оставлены; перезапуск только маркерами этого приложения Passenger.

[Запись второго релиза](deployment-followup-2026-11-28.json), [публичная проверка](seo-production-followup-validation-2026-11-28.json).

## Первая SEO-выкладка 28 ноября 2026 года

Версия: **seo-20261128-7ac89e45c598**.

[Запись о выкладке](deployment-2026-11-28.json), [публичная проверка](seo-production-validation-2026-11-28.json).

SHA-256 исходного архива: **7ac89e45c5983e99a09398a7e851fce2c06ea49b06283516d1b2c063663c2129**. Архив содержит SEO-изменения и сохранение MySQL-настроек; последующие изменения эксплуатационной документации и настроек хостинга записаны отдельно.

Резервная копия:

    /var/www/u3568610/data/backups/akvagidroservice/seo-20261128T123707Z

Внутри: database.sql.gz (mysqldump single-transaction), app.tar.gz, static.tar.gz, media.tar.gz, прежние .htaccess/passenger_wsgi.py и manifest.json с контрольными суммами. Каталог приватный, вне document root.

Каталог релиза:

    /var/www/u3568610/data/apps/akvagidroservice/releases/seo-20261128-7ac89e45c598

Сохранены исходный архив, staging-validation.json, cutover.json, собранная статика и app-before — предыдущий код.

До переключения прошли Django check, проверка отсутствия новых миграций, migrate --plan, collectstatic и 18 HTTP-проверок Client на реальном MySQL. Для staging аналитика и уведомления отключались переменными процесса; production .env не редактировался. GET не изменили количество заявок/отзывов/услуг/кейсов. Локально: 221 Django-тест, 11 JavaScript и 19 проверок старого механизма релизов.

Системный python3 — 3.6.8; для manage.py нужен venv/bin/python. У Python 3.12 на этом сервере stdlib SQLite 3.26, ниже требования Django 5.2. Полный изолированный suite с SQLite запускается локально/в CI; staging проверяется на действующем MySQL запросами GET без форм и изменения контента.

## Настройки HTTP

Прямое редактирование nginx для этого пользователя недоступно. Настройки выполнены через ISPmanager и .htaccess только данного сайта.

В ISPmanager:

- redirect_www = off_www.
- redirect_http = off.
- srv_gzip = on.
- К nginx_static_ext добавлены webp,avif,woff,woff2,ico.
- Кэш статики сохранён на 45 дней: WebP теперь получает Cache-Control max-age=3888000.
- TLS-сертификат и настройки обработчика сохранены.

В document root установлен [deploy/regru.htaccess](../deploy/regru.htaccess). Он даёт прямой 301 с www/HTTP на основной HTTPS-домен без :443, сохраняет путь/query и оставляет исключение ACME. За frontend nginx учитывается HTTPS и X-Forwarded-Proto хостинга.

Встроенные редиректы ISPmanager должны оставаться выключенными: раньше они создавали цепочку через HTTP/:443. При изменении правил проверять три варианта http, https www и http www, включая URL услуги с UTM/yclid.

HSTS с includeSubDomains/preload не включён. nginx-seo.conf.example — пример для административного доступа, не действующий конфиг REG.RU.

## Последующие обновления

1. Проверить источник изменений, тесты, секреты и совместимость с venv. Для текущего сайта не использовать Beget/systemd-скрипты.
2. Подключиться штатным SSH/SFTP. Секреты вводить через защищённую авторизацию, не параметры командной строки.
3. Создать приватную копию MySQL, кода, статики, media, startup и .htaccess. Локальную SQLite не переносить поверх MySQL.
4. Подготовить новый source отдельно. Скопировать существующий .env на сервере с режимом 0600; подключить стабильный public/media.
5. Выполнить проверки через venv/bin/python. При новых миграциях сначала оценить данные и MySQL DDL: общего транзакционного отката схемы MySQL нет.
6. Собрать staticfiles отдельно. Перенести в public/static, сохраняя старые hashed assets; manifest заменить последним. Публичным каталогам нужны права прохода, файлам — чтение веб-сервером.
7. Переключить только код, сохранив предыдущий app. Проверить стабильные app/media, app/staticfiles и сохранность .env.
8. Перезапустить только это приложение Passenger. На текущем тарифе passenger-config restart-app без instance не работает из-за нескольких экземпляров; в этой выкладке сработал стандартный маркер document-root/tmp/restart.txt.
9. Проверить HTTPS, sitemap URL, robots/canonical/OG/schema/404, assets/кэш и интерфейс форм. Открытие формы не подтверждает доставку заявки/цели.

## Возврат версии

Предыдущий код — app-before в каталоге релиза. При неизменной схеме вернуть только код, восстановить прежний staticfiles.json из бэкапа, сохранить старые assets и обновить маркер Passenger. Действующий app при возврате также сохранить.

MySQL и media **не восстанавливать автоматически** при возврате кода: после релиза могли появиться новые обращения. Для восстановления данных нужна отдельная оценка и сохранение более поздних записей.

Исходный .htaccess и обезличенная выгрузка параметров сайта сохранены. Прежние параметры: redirect_www=from_www, redirect_http=on, srv_gzip=off; nginx_static_ext без добавленных webp,avif,woff,woff2,ico. Возврат этих настроек восстановит старую цепочку и нужен только при неисправности новых правил.

Копии на том же хостинге не заменяют внешнее резервирование. Старые копии других проектов не удалялись.

## Старый Beget VPS

Предыдущая инструкция относилась к 155.212.143.18, /var/www/pro4istka, Gunicorn и pro4istka.service. На 28.11.2026 этот IP не является DNS-назначением сайта.

scripts/deploy.sh, ssh_deploy.py, server_release.py и bootstrap_server.py сохранены для старого окружения. deploy.sh теперь требует явного ZASOR_DEPLOY_HOST и не отправляет сайт на старый сервер по умолчанию. Проверки этих скриптов в CI сохранены; они не являются механизмом публикации текущего REG.RU/Passenger.
