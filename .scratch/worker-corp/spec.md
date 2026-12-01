Status: resolved

# Daneel_Worker_Corp: анализ логов

## Проблема

В `ARCHITECTURE.md` после `Daneel_Worker_Home` запланирован воркер для рабочих задач: логи, документы, письма. Сейчас файловые инструменты умеют читать файл целиком, но не помогают быстро найти ошибки в большом логе.

## Решение

1. Добавить профиль `CORP_AGENT` в `daneel/agents/router.py` с маркерами `лог`, `log`, `журнал`, `ошибк`, `error`, `warn`.
2. Добавить `daneel/agents/corp.py` с инструментами `search_log` и `summarize_log`.
3. Инструменты работают только с файлами внутри `DANEEL_WORKSPACE`, читают UTF-8 с заменой ошибок декодирования и ограничивают вывод.
4. Профиль corp использует тяжёлую модель (общее правило для не-general агентов) и отображается в статусе.

## Истории пользователей

1. As a user, I want to ask «найди ошибки в app.log» and get matching lines with numbers.
2. As a user, I want a quick summary of a log: line count, ERROR/WARN counts, first and last lines.
3. As a user, I want the agent to refuse paths outside the workspace.
4. As a developer, I want routing and tools testable without a model.

## Решения по реализации

- `search_log(path, pattern, max_matches=50)` — подстроковый поиск без регулярных выражений (проще и предсказуемее).
- `summarize_log(path)` — агрегаты и первые/последние строки.
- Лимиты: 64 KB на файл, 50 совпадений, 200 строк сводки.
- Инструменты выполняются без подтверждения, как остальные встроенные.

## Вне скоупа

- Парсинг структурированных логов (JSON), генерация писем, мультиагентный parallel dispatch.
- Изменение логов.

## Дополнительные заметки

Профиль реализован по ADR-0001: агент — это промпт и инструменты внутри существующего цикла `Conversation`.
