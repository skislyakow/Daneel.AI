Status: resolved

# Инструменты записи файлов в границах workspace

## Проблема

Агент умеет читать файлы внутри `DANEEL_WORKSPACE`, но не может подготовить или изменить текст: любую такую задачу приходится делать вручную. Нужны инструменты записи, которые не выходят за границы рабочей директории и не выполняются молча.

## Решение

Добавить два инструмента с явным opt-in `DANEEL_ENABLE_WRITE_TOOLS=1` (дополнительно к `DANEEL_ENABLE_FS_TOOLS=1`): `write_file` и `append_file`. Оба получают корень из `DANEEL_WORKSPACE`, резолвят путь через `Path.resolve()` и отклоняют выход за границу. Инструменты выполняются без подтверждения (`requires_confirmation=False`). Лимит размера содержимого — тот же, что у чтения (`max_file_bytes`, по умолчанию 64 КБ).

## Истории пользователей

1. As a user, I want the agent to write a text file into my workspace, so that it can prepare notes or code.
2. As a user, I want to append to an existing file, so that the agent can extend my notes.
3. As a user, I want writes to happen without a confirmation dialog, so that the dialogue is not interrupted.
4. As a user, I want writes rejected outside the workspace, so that private files stay untouched.
5. As a user, I want write tools disabled by default, so that a new install stays read-only.
6. As a developer, I want the tools testable through the registry with a temporary workspace.

## Решения по реализации

- Новый модуль `daneel/tools/filesystem.py` расширяется фабрикой `create_write_tools(workspace, *, max_file_bytes=...)`.
- Инструменты возвращают читаемые строки-результаты, а не бросают исключения: «path outside workspace», «file too large», «not a file», «cannot write» и т.п.
- Оба инструмента имеют `requires_confirmation=False`; реестр по-прежнему поддерживает подтверждение для будущих инструментов.
- `Settings` получает поле `enable_write_tools` из окружения; `main.py` регистрирует инструменты при inclusion-флаге.
- Создание родительских каталогов внутри workspace разрешено.
- Удаление, переименование, запуск команд и работа вне workspace остаются вне скоупа.

## Решения по тестированию

- Тесты через `ToolRegistry.call()` без подтверждения, на `tmp_path` как workspace.
- Проверки: создание файла, добавление, отказ на `..`, отказ на абсолютный путь вне workspace, лимит размера, выполнение без подтверждения.

## Вне скоупа

- Удаление и переименование файлов.
- Запись бинарных файлов.
- Изменение системного промпта и языковых правил.

## Comments

- 2026-11-29: реализовано в `daneel/tools/filesystem.py` (`create_write_tools`) и зарегистрировано в `main.py` под отдельным флагом `DANEEL_ENABLE_WRITE_TOOLS=1`. Инструменты выполняются без подтверждения; тесты через `ToolRegistry.call()` покрывают запись, выход за workspace и лимит размера.
