"""Пользовательский интерфейс и цикл обработки команд."""

import shlex
from study_agent.models import TaskStatus
from study_agent.service import (
    StudyAgentService,
    StudyServiceError,
    DATETIME_FORMAT,
)


class StudyCLI:
    """Консольный интерфейс учебного агента."""

    def __init__(self, service: StudyAgentService) -> None:
        self._service = service
        self._is_running = True

    def run(self) -> None:
        """Главный цикл приема команд."""
        print("=" * 60)
        print("Добро пожаловать в Study-agent!")
        print("Введите 'help' для просмотра команд или 'exit' для выхода.")
        print("=" * 60)

        while self._is_running:
            try:
                user_input = input("\n[Study-agent] > ").strip()
                if not user_input:
                    continue
                self._handle_command(user_input)
            except (KeyboardInterrupt, EOFError):
                print("\nПринудительное завершение...")
                self._cmd_exit()

    def _handle_command(self, raw_command: str) -> None:
        """Разбор команды и вызов обработчиков с перехватом ошибок."""
        try:
            tokens = shlex.split(raw_command)
        except ValueError as err:
            print(f"[Ошибка разбора ввода]: {err}")
            return

        command = tokens[0].lower()
        args = tokens[1:]

        handlers = {
            "help": self._cmd_help,
            "add": self._cmd_add,
            "list": self._cmd_list,
            "done": self._cmd_done,
            "status": self._cmd_status,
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
        except Exception as exc:  # pylint: disable=broad-except
            print(f"[Непредвиденная ошибка]: {exc}")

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
        print(f"\nЗадание #{task.id} по предмету '{task.subject}' успешно сохранено!")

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
            except ValueError:
                valid = ", ".join([s.value for s in TaskStatus])
                raise ValueError(
                    f"Неверный статус: '{status_input}'. Допустимые: {valid}"
                )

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
        for t in tasks:
            print(
                f"{t.id:<4} | {t.subject[:15]:<15} | "
                f"{t.deadline.strftime('%d.%m.%Y %H:%M'):<16} | "
                f"{t.status.value:<11} | {t.description}"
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

        try:
            task_id = int(args[0])
        except ValueError:
            raise ValueError("Идентификатор задания должен быть целым числом.")

        updated = self._service.set_task_status(task_id, TaskStatus.DONE)
        print(
            f"Задание #{updated.id} ('{updated.subject}') " f"отмечено как выполненное!"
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

        try:
            task_id = int(args[0])
        except ValueError:
            raise ValueError("Идентификатор задания должен быть целым числом.")

        status_input = args[1].lower()
        try:
            new_status = TaskStatus(status_input)
        except ValueError:
            valid = ", ".join([s.value for s in TaskStatus])
            raise ValueError(
                f"Некорректный статус '{status_input}'. Допустимые: {valid}"
            )

        updated = self._service.set_task_status(task_id, new_status)
        print(f"Статус задания #{updated.id} изменен на '{updated.status.value}'.")

    def _cmd_exit(self, args: list = None) -> None:
        if args:
            raise ValueError(
                "Команда 'exit' не принимает аргументов. Использование: exit"
            )
        print("Штатное завершение работы Study-agent. До свидания!")
        self._is_running = False
