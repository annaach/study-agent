"""Пользовательский интерфейс и цикл обработки команд."""

import builtins
import os
import shlex
import sys
from typing import Optional
from study_agent.books_api import BookApiError, search_books
from study_agent.models import TaskStatus
from study_agent.service import StudyAgentService, StudyServiceError, DATETIME_FORMAT
from study_agent.storage import StorageError
from study_agent.chat import ChatSession, LlmError

MAX_INPUT_LENGTH = 1000
_ORIGINAL_INPUT = builtins.input


class StudyCLI:
    """Консольный интерфейс учебного агента."""

    def __init__(
        self,
        service: StudyAgentService,
        chat_session: Optional[ChatSession] = None,
    ) -> None:
        self._service = service
        self._chat_session = chat_session if chat_session is not None else ChatSession()
        self._is_running = True

    def _read_input(self, prompt: str) -> str:
        """Считать строку ввода со строгой проверкой кодировки."""
        if (
            builtins.input is _ORIGINAL_INPUT
            and hasattr(sys.stdin, "buffer")
            and (not sys.stdin.isatty() or os.name != "nt")
        ):
            sys.stdout.write(prompt)
            sys.stdout.flush()
            raw_line = sys.stdin.buffer.readline()
            if not raw_line:
                raise EOFError
            encoding = sys.stdin.encoding or "utf-8"
            return raw_line.decode(encoding, errors="strict")

        return input(prompt)

    def run(self) -> None:
        """Главный цикл приема команд."""
        print("=" * 60)
        print("Добро пожаловать в Study-agent!")
        print("Введите 'help' для просмотра команд или 'exit' для выхода.")
        print("=" * 60)

        while self._is_running:
            try:
                user_input = self._read_input("\n[Study-agent] > ").strip()
                if not user_input:
                    continue
                self._handle_command(user_input)
            except (KeyboardInterrupt, EOFError):
                print("\nПринудительное завершение...")
                self._cmd_exit()
            except UnicodeDecodeError:
                print("[Ошибка разбора ввода]: Некорректная кодировка ввода.")

    def _handle_command(self, raw_command: str) -> None:
        """Разбор команды и вызов обработчиков с перехватом ошибок."""
        if len(raw_command) > MAX_INPUT_LENGTH:
            print(
                f"[Ошибка разбора ввода]: Превышена максимальная длина команды "
                f"({MAX_INPUT_LENGTH} символов)."
            )
            return

        try:
            tokens = shlex.split(raw_command)
        except ValueError as err:
            print(f"[Ошибка разбора ввода]: {err}")
            return

        if not tokens:
            return

        command = tokens[0].lower()
        args = tokens[1:]

        handlers = {
            "help": self._cmd_help,
            "add": self._cmd_add,
            "list": self._cmd_list,
            "done": self._cmd_done,
            "status": self._cmd_status,
            "books": self._cmd_books,
            "chat": self._cmd_chat,
            "exit": self._cmd_exit,
            "quit": self._cmd_exit,
        }

        handler = handlers.get(command)
        if not handler:
            print(
                f"[Ошибка]: Неизвестная команда '{command}'. "
                f"Введите 'help' для просмотра доступных команд."
            )
            return

        try:
            handler(args)
        except (ValueError, StudyServiceError) as exc:
            print(f"[Ошибка выполнения]: {exc}")
        except BookApiError as exc:
            print(f"[Ошибка API]: {exc}")
        except StorageError as exc:
            print(f"[Ошибка хранилища]: {exc}")
        except Exception as exc:  # pylint: disable=broad-except
            print(f"[Непредвиденная ошибка]: {exc}")

    def _parse_task_id(self, raw_id: str) -> int:
        """Разбор и проверка идентификатора задания."""
        try:
            task_id = int(raw_id)
        except ValueError as exc:
            raise ValueError("Идентификатор задания должен быть целым числом.") from exc
        if task_id <= 0:
            raise ValueError(
                "Идентификатор задания должен быть положительным целым числом."
            )
        return task_id

    def _cmd_help(self, args: list) -> None:
        """Справка по командам."""
        if args:
            raise ValueError(
                "Команда 'help' не принимает аргументов. Использование: help"
            )

        print("\nСписок команд:")
        print("  add <предмет> <описание> <дедлайн>")
        print(
            "      Добавить задание. Если значение содержит пробелы, "
            "заключайте его в кавычки."
        )
        print(f'      Формат даты: "{DATETIME_FORMAT}"')
        print('      Пример: add "Матан" "Задачи 1-10" "2026-10-25 18:00"')
        print("  list [new|in_progress|done]  - Показать задачи (по дедлайну)")
        print("  done <id>                    - Быстро отметить выполненным")
        print("  status <id> <статус>         - Установить статус задания")
        print("  books <запрос>               - Найти книги по теме (Open Library)")
        print("  chat                         - Перейти в режим диалога с моделью")
        print("  help                         - Показать эту справку")
        print("  exit / quit                  - Штатно завершить работу")

    def _cmd_add(self, args: list) -> None:
        if len(args) != 3:
            msg = (
                "Недостаточно аргументов."
                if len(args) < 3
                else "Слишком много аргументов."
            )
            raise ValueError(
                f"{msg}\n"
                f'Использование: add <предмет> <описание> "{DATETIME_FORMAT}"'
            )

        task = self._service.add_task(args[0], args[1], args[2])
        print(
            f"\nЗадание #{task.id} по предмету '{task.subject}' " "успешно сохранено!"
        )

    def _cmd_list(self, args: list) -> None:
        if len(args) > 1:
            raise ValueError(
                "Слишком много аргументов.\n"
                "Использование: list [new|in_progress|done]"
            )

        filter_status = None
        if len(args) == 1:
            status_input = args[0].lower()
            try:
                filter_status = TaskStatus(status_input)
            except ValueError as exc:
                valid = ", ".join(s.value for s in TaskStatus)
                raise ValueError(
                    f"Неверный статус: '{status_input}'. Допустимые: {valid}"
                ) from exc

        tasks = self._service.list_tasks(status_filter=filter_status)
        if not tasks:
            print("Список заданий пуст.")
            return

        print(f"\nНайдено заданий: {len(tasks)}")
        print("-" * 65)
        print(
            f"{'ID':<4} | {'Предмет':<15} | {'Дедлайн':<16} | "
            f"{'Статус':<11} | {'Описание'}"
        )
        print("-" * 65)
        for task in tasks:
            print(
                f"{task.id:<4} | {task.subject[:15]:<15} | "
                f"{task.deadline.strftime('%d.%m.%Y %H:%M'):<16} | "
                f"{task.status.value:<11} | {task.description}"
            )
        print("-" * 65)

    def _cmd_done(self, args: list) -> None:
        if len(args) != 1:
            msg = (
                "Недостаточно аргументов."
                if len(args) < 1
                else "Слишком много аргументов."
            )
            raise ValueError(f"{msg}\nИспользование: done <id>")

        task_id = self._parse_task_id(args[0])
        updated = self._service.set_task_status(task_id, TaskStatus.DONE)
        print(
            f"Задание #{updated.id} ('{updated.subject}') " "отмечено как выполненное!"
        )

    def _cmd_status(self, args: list) -> None:
        if len(args) != 2:
            msg = (
                "Недостаточно аргументов."
                if len(args) < 2
                else "Слишком много аргументов."
            )
            raise ValueError(
                f"{msg}\nИспользование: status <id> <new|in_progress|done>"
            )

        task_id = self._parse_task_id(args[0])
        status_input = args[1].lower()
        try:
            new_status = TaskStatus(status_input)
        except ValueError as exc:
            valid = ", ".join(s.value for s in TaskStatus)
            raise ValueError(
                f"Некорректный статус '{status_input}'. Допустимые: {valid}"
            ) from exc

        updated = self._service.set_task_status(task_id, new_status)
        print(f"Статус задания #{updated.id} изменен на " f"'{updated.status.value}'.")

    def _cmd_books(self, args: list) -> None:
        """Поиск книг через внешний API Open Library."""
        if len(args) != 1:
            if len(args) < 1:
                msg = "Недостаточно аргументов."
            else:
                msg = (
                    "Слишком много аргументов. "
                    "Если запрос содержит пробелы, заключите его в кавычки."
                )
            raise ValueError(f"{msg}\nИспользование: books <запрос>")

        books = search_books(args[0])
        if not books:
            print("Книги по вашему запросу не найдены.")
            return

        print(f"\nНайдено книг (показано {len(books)}):")
        print("-" * 65)
        for index, book in enumerate(books, start=1):
            authors = ", ".join(book.authors) if book.authors else "Автор не указан"
            year = str(book.year) if book.year is not None else "год не указан"
            print(f"{index}. {book.title} — {authors} ({year})")
        print("-" * 65)

    def _cmd_chat(self, args: list) -> None:
        """Запустить интерактивный режим диалога с языковой моделью."""
        if args:
            raise ValueError(
                "Команда 'chat' не принимает аргументов. Использование: chat"
            )

        print(
            "Чат запущен. Введите /clear для очистки истории " "или /exit для выхода."
        )
        while self._is_running:
            try:
                user_input = self._read_input("\n[Chat] > ").strip()
            except UnicodeDecodeError:
                print("[Ошибка разбора ввода]: Некорректная кодировка ввода.")
                continue

            if not user_input:
                continue

            if len(user_input) > MAX_INPUT_LENGTH:
                print(
                    f"[Ошибка разбора ввода]: Превышена максимальная длина "
                    f"сообщения ({MAX_INPUT_LENGTH} символов)."
                )
                continue

            command = user_input.lower()
            if command == "/exit":
                print("Выход из режима чата.")
                return
            if command == "/clear":
                self._chat_session.clear()
                print("История чата очищена.")
                continue

            try:
                reply = self._chat_session.send(user_input)
            except (ValueError, LlmError) as exc:
                print(f"[Ошибка чата]: {exc}")
                continue

            print(reply)

    def _cmd_exit(self, args: Optional[list] = None) -> None:
        if args:
            raise ValueError(
                "Команда 'exit' не принимает аргументов. Использование: exit"
            )
        print("Штатное завершение работы Study-agent. До свидания!")
        self._is_running = False
