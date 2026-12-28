Status: resolved
Type: task

# 11 — Интерфейс Daneel в стиле TUI OpenCode

## Источник

`.scratch/agent-bench/opencode-tui/notes.md` (разбор `packages/tui/src/ui/dialog.tsx`, `theme/system.ts`, `component/dialog-model.tsx`).

## Цель

Перерисовать Textual TUI Daneel под визуальный язык OpenCode, сохранив все функции Daneel и исправив неудобное окно подтверждения.

## Шаги

1. **Диалог подтверждения:** плоская поверхность без тяжёлой рамки, inset 3, приподнятый футер с подсказками слева и компактными кнопками справа, `Enter`/`y` и `Esc`/`n`.
2. **Палитры команд/аргументов/сессий/моделей:** плоский список, inset 3, подсветка выбранной строки, приглушённая правая колонка, увеличенная max-height.
3. **Сообщения и ввод:** выровнять отступы к 3 ячейкам, сохранить левую полосу-акцент.
4. **Статус:** активная модель, failover, workspace в приглушённой строке.

## Comments

- 2026-12-24 — first pass: confirmation dialog and palette restyled.
- 2026-12-24 — full pass: standard Textual `Header` replaced with compact `#topbar` (`Daneel.AI · model · session`), chat log blocks and composer aligned to 3-cell inset, footer hints (`#hints`) and palette hints (`#palette-hints`) added, `daneel`/`daneel-light` themes tuned to OpenCode's neutral gray scale with cyan accent, `ConfirmScreen` placed at the top quarter (`padding-top: 4`) with flat 60-wide layout and raised footer band. Geometry and Allow click verified headlessly; `uv run pytest -q` → 187 passed. Awaiting user eye-check (buttons included).

## Критерии готовности

- Весь интерфейс (шапка, лог, композер, палитры, окно подтверждения, темы) выдержан в стиле OpenCode.
- Клавиши `Enter`/`y`/`Esc`/`n` и клики по кнопкам работают.
- Все существующие тесты TUI проходят; пользователь подтвердил глаз-чек.
- 2026-12-28 — пользователь подтвердил итоговый живой стек 01..13 («проверил, работает — можно вливать в main»); тикет закрыт как `resolved`, изменения влиты в `main`.
