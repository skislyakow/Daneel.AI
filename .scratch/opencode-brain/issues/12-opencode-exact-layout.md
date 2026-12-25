Status: ready-for-human
Type: task

# 12 — Точная раскладка OpenCode: разрешения вместо композера

## Источник

`anomalyco/opencode`, `packages/tui/src/routes/session/permission.tsx` (`PermissionPrompt`, `SessionQuestion`), `ui/dialog.tsx`, `component/prompt/metadata.tsx`.

## Ключевое отличие от текущего Daneel

Запрос на чтение/создание/изменение файла в OpenCode — **не центрированный modal**, а полноширинная панель на месте поля ввода внизу чата:

- `left/right: 0`, `maxHeight: 15`, только левая циановая граница, фон `background.raised.base`;
- шапка `△ Permission required` + строка с иконкой/путём;
- тело: для `edit` — diff с нумерацией и цветами добавления/удаления, для остальных — отступ 1 с путями/паттернами;
- футер: слева варианты `allow once` / `always allow` / `reject` с подсветкой активного, справа `⇆ select · enter confirm`, `Escape` = reject.

## Шаги

1. `OpencodeBrain.confirm` возвращает решение `once`/`always`/`reject` вместо `bool`.
2. `PermissionPanel` в `daneel/tui.py`: панель на месте `#composer`, шапка, тело с превью файла/diff, футер с тремя вариантами и подсказками; клавиши `←/→`, `h/l`, `Enter`, `Esc`, `y/a/n`, клики по вариантам.
3. Привести метки шапки/композера/палитр к порядку OpenCode (модель · агент · сессия · папка).
4. Тесты на решения и панель; глаз-чек пользователя.

## Comments

- 2026-12-25 — `PermissionPanel` реализован как полноширинная панель на месте композера (`dock: bottom`, левая циановая граница, `△ Permission required`, строка действия/путей, превью diff, футер с `allow once` / `always allow` / `reject` и подсказками). `OpencodeBrain.confirm` возвращает `once`/`always`/`reject`; клавиши `←/→`, `h/l`, `Tab`, `Enter`, `Esc`, `y/a/n` и клики по вариантам проверены. `#topbar` теперь показывает модель · агент · сессию. `uv run pytest -q` → 188 passed. Awaiting user eye-check.

## Критерии готовности

- Запрос на создание/чтение файла появляется **на месте поля ввода**, а не по центру.
- Работают три варианта (`once`, `always`, `reject`) и все клавиши.
- Функциональность Daneel (`/find`, `/export`, локализация, failover, MCP) сохранена.
