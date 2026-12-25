# UptimeMonitor


## Структура папок

```text
uptimeMonitor/
├── api/
│   ├── uptimemonitor/  # общий Python-бэкенд; API, затем worker и dispatcher
│   └── tests/         # тесты бэкенда
├── migrations/        # Alembic
├── docs/              # архитектура, учебный план и тематическая документация
└── pyproject.toml     # зависимости и установка пакета из api
```

Frontend на React будет добавлен отдельно. Существующие пустые `monitor/` и
`alerts/` пока не используются; разные процессы будут использовать общий пакет.

## Шпаргалка для разработки в PowerShell

Запусти Docker Desktop и открой PowerShell в корне проекта. При первой настройке
подготовь `.env` по образцу `.env.example` и выполни `poetry install --with dev`.

### Каждый день — API с автоперезагрузкой

```powershell
docker compose stop api                  # Освободить порт 8000
docker compose up -d --wait db           # Запустить PostgreSQL
$env:DB_HOST = "127.0.0.1"
$env:DB_PORT = "5433"
poetry run alembic upgrade head          # Применить новые миграции
poetry run uvicorn uptimemonitor.main:app --reload
```

Открой [Swagger](http://localhost:8000/docs) или [проверь API](http://localhost:8000/health).
После сохранения кода Uvicorn перезапустится сам. Остановка — `Ctrl+C`.
Переменные `$env:` действуют в текущем окне PowerShell.

### Перед коммитом

Во втором терминале из корня проекта с настроенным тестовым томом `uptime_test_data`:

```powershell
docker compose up -d --wait test-db      # Тестовая PostgreSQL на порту 55432
poetry run ruff check api                # Проверить код
poetry run ruff format --check api       # Проверить форматирование
poetry run pytest -q api/tests           # Запустить тесты
```

### Запуск целиком в Docker

Останови локальный Uvicorn. После применения миграций выполни
`docker compose up -d --build --wait api`. Контейнер API подключается к `db:5432`.
Повтори команду после изменения кода. Если код прежний, можно опустить `--build`.

- `docker compose ps` — посмотреть состояние контейнеров.
- `docker compose logs -f api` — смотреть логи API в Docker.
- `docker compose stop` — остановить контейнеры проекта.

## Тесты авторизации

Запускай из корня проекта с настройками приложения в `.env`. Пакеты pytest и HTTPX
входят в группу dev. Для проверки HTTP-ошибок достаточно выполнить
`poetry run pytest -q api/tests/test_http_errors.py` без запущенной PostgreSQL.

Для полного прогона создай отдельную базу, например `uptimemonitor_test`, и укажи
её в `TEST_DATABASE_URL` в `.env`. Используй драйвер `postgresql+asyncpg`, адрес без
query-параметров и имя базы с окончанием `_test`, отличное от `DB_NAME`.
Пользователю тестовой БД нужно право создавать схемы.

```powershell
poetry run pytest -q api/tests
```

HTTPX вызывает FastAPI внутри процесса. Каждый интеграционный тест создаёт свою
схему с таблицами по ORM и начальными ролями, затем удаляет эту схему.
Отдельные подключения видят реальные коммиты. Миграции Alembic проверяются отдельно.

## GitHub Actions

[Backend CI](.github/workflows/ci.yml) запускается при push и pull request.
Для ручного запуска после добавления файла в main открой Actions → Backend CI → Run workflow.
Внутри запуска открой задание backend и нужный шаг для просмотра журнала.

GitHub поднимает временные PostgreSQL 18 и Redis, устанавливает зависимости из
`poetry.lock`, запускает Ruff, применяет миграции к пустой БД, сверяет схему с ORM,
выполняет тесты и собирает Docker-образ. Redis пока проверяется только на готовность.
Для CI все параметры БД задаёт workflow. Локальный `.env` хранится на компьютере.

## План и принятые решения

- [Актуальное техническое задание, версия 3.0](UptimeMonitor_TZ_v2.md).
- [Архитектура и границы ответственности](docs/architecture.md).
- [Учебный план, фактический прогресс и ближайшее задание](docs/learning-plan.md).
- [Правила работы наставника и ревью](AGENTS.md).
