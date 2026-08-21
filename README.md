# АкваГидроСервис

Django-сайт компании «АкваГидроСервис». Исходная версия репозитория импортирована из production-сервера Beget 21 августа 2026 года.

## Локальный запуск

Требуется Python 3.10 или новее.

```bash
python -m venv .venv
```

Активируйте окружение и установите зависимости:

```bash
python -m pip install -r requirements.lock
```

`requirements.lock` фиксирует версии, работающие на production. `requirements.txt` хранит допустимые диапазоны прямых зависимостей.

Скопируйте `.env.example` в `.env`, затем выполните:

```bash
python manage.py migrate
python manage.py runserver
```

## Проверки

```bash
python manage.py test
python manage.py check
```

## Данные и секреты

В Git намеренно не включаются:

- `.env` и production-секреты;
- `db.sqlite3` и резервные копии базы;
- `media/` с пользовательскими загрузками;
- `staticfiles/`, создаваемая командой `collectstatic`;
- виртуальные окружения, архивы и служебные копии.

Перед каждым production-деплоем требуется отдельная резервная копия SQLite и `media/`. Локальную базу нельзя загружать поверх production-базы.
