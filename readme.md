# A/B Testing System

Веб-приложение для автоматизированного анализа результатов A/B-экспериментов.

## Описание

- Позволяет загружать данные экспериментов (CSV или вручную)
- Автоматически определяет тип метрики и выбирает статистический тест
- Выполняет частотный, байесовский и bootstrap-анализ
- Визуализирует результаты (графики, доверительные интервалы)
- Поддерживает регистрацию и аутентификацию пользователей

## Технологии
- Backend: FastAPI (Python), SQLite
- Frontend: React, TypeScript, Vite
- Контейнеризация: Docker, Docker Compose

## Быстрый старт

1. Клонируйте репозиторий:
   ```bash
   git clone <repo-url>
   cd ab-testing-system
   ```
2. Запустите сервисы через Docker Compose:
   ```bash
   docker compose up -d --build
   ```
3. Откройте фронтенд в браузере:
   - http://localhost:5173
4. Документация API (Swagger UI):
   - http://localhost:8000/docs

## Примечания
- Для работы требуется Docker и Docker Compose
- Все данные сохраняются в локальной базе SQLite внутри контейнера backend
- Для остановки:
   ```bash
   docker compose down
   ```
