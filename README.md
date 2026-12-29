# UptimeMonitor

## Шпаргалка для разработки в PowerShell

Запусти Docker Desktop и открой PowerShell в корне проекта. При первой настройке
подготовь `.env` по образцу `.env.example` и выполни `poetry install --with dev`.

### Запуск в Docker с локальной почтой

При первой настройке запиши в `MAIL_TOKEN_KEY` файла `.env` случайный ключ
длиной от 32 символов. Сгенерировать его можно локально командой
`poetry run python -c "import secrets; print(secrets.token_urlsafe(48))"`.
API и dispatcher используют один ключ. Его замена сделает ожидающие письма недействительными.

Останови локальный Uvicorn через `Ctrl+C`. Из корня проекта выполни

```powershell
docker compose up -d --wait db
$env:DB_HOST = "127.0.0.1"
$env:DB_PORT = "5433"
poetry run alembic upgrade head
docker compose --profile mail up -d --build --wait api mailpit dispatcher
```

1. В [Swagger](http://localhost:8000/docs) вызови `POST /api/v1/auth/register`
   с уникальным именем, адресом вроде `tester@example.org` и паролем длиной от 12 символов.
2. Открой [Mailpit](http://127.0.0.1:8025), перейди по ссылке из письма и нажми
   «Подтвердить почту». Ссылка действует 24 часа и срабатывает один раз.
3. В том же Swagger войди через `POST /api/v1/auth/login` и вызови `GET /api/v1/me`.
   Ожидается `email_verified: true`. Поле `verification_delivery` показывает статус отправки.

Для нового письма после входа вызови `POST /api/v1/auth/resend-verification`.
Передай `csrf_token` из ответа входа в заголовке `X-CSRF-Token`.
Между письмами должна пройти минута. Первое письмо входит в лимит пяти за час.
После повторного запроса используй последнюю ссылку.

Повтори команду после изменения кода. Если код прежний, можно опустить `--build`.

- `docker compose ps` — посмотреть состояние контейнеров.
- `docker compose logs -f api` — смотреть логи API в Docker.
- `docker compose --profile mail stop` — остановить контейнеры проекта.

### Каждый день — API с автоперезагрузкой

Для писем оставь запущенными Mailpit и dispatcher из предыдущего раздела.
Без dispatcher задания останутся в PostgreSQL до следующего запуска.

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
