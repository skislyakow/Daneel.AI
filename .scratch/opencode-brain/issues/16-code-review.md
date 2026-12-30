Status: resolved
Type: task

# 16 — Ревью кода: /review (git diff и GitLab MR)

## Цель

Слэш-команда `/review` для проверки незакоммиченных/индексированных изменений, сравнения с базовой веткой и Merge Request GitLab с выводом `ReviewVerdict` в бордер-панель чата и сохранением в историю сессии.

## Важное уточнение по API

В установленном `opencode-py` 1.8.0 (и последнем 1.8.3 на PyPI) **модуля `opencode.review` нет**, как и встроенной поддержки `GITLAB_TOKEN`/`GL_TOKEN`/`glab`. Из SDK доступен только `AsyncCodeReviewer` (`opencode.workflows`): `review_diff(diff, *, task, plan, directory) -> ReviewVerdict` с `ToolExecutor.read_only(directory)`. Поэтому сборка диффов (git + GitLab API) реализована в ядре Daneel (`daneel/review.py`), а оценка — через настоящий `AsyncCodeReviewer`.

## Решение

- `daneel/review.py`: `collect_diff()` (`git diff HEAD` → `git diff --cached`, `staged`, `base <branch>...HEAD` с валидацией имени ветки, GitLab MR `/api/v4/projects/<encoded path>/merge_requests/<iid>/changes` с токеном из `GITLAB_TOKEN` / `GL_TOKEN` / `glab auth token`); `run_code_review()` через `AsyncCodeReviewer` на отдельном клиенте без `ask`-правил с учётом `ModelPolicy`; `ReviewError` с локализуемым `message_key`.
- `daneel/commands.py`, `daneel/tui.py`: `/review` с палитрой аргументов (`uncommitted`, `staged`), парсинг `base <branch>` и MR URL; панель `.review-panel` с вердиктом, счётчиками critical/major/minor, замечаниями (файл:строка, предложение), временем и стоимостью; пустой дифф и ошибки git/GitLab — через `self.notify()` без LLM-запроса; результат сохраняется в SQLite текущей сессии.
- `daneel/i18n.py`: строки en/ru для всех вариантов команды, ошибок и панели.

## Проверка

`uv run pytest -q` → 219 passed (`tests/test_review.py` + тесты TUI: палитра и парсинг, пустой дифф, ошибки токена/API, панель вердикта, история).
- 2026-12-30 — пользователь уточнил способ использования и подтвердил публикацию: «тогда пока коммить и пуш в main». Тикет `resolved`, ветка влита fast-forward.
