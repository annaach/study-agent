"""Точка входа для запуска консольного прототипа Study-agent."""

import sys
from study_agent.cli import StudyCLI
from study_agent.service import StudyAgentService
from study_agent.storage import InMemoryStorage


def main() -> None:
    """Инициализация зависимостей и запуск CLI."""
    storage = InMemoryStorage()
    service = StudyAgentService(storage=storage)
    cli = StudyCLI(service=service)
    cli.run()


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:  # pylint: disable=broad-except
        print(f"Критическая ошибка запуска: {exc}", file=sys.stderr)
        sys.exit(1)
