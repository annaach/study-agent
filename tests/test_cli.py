"""Тесты консольного интерфейса (CLI) и обработки ошибочного ввода."""

from typing import List
import pytest
from study_agent.cli import MAX_INPUT_LENGTH, StudyCLI
from study_agent.service import StudyAgentService
from study_agent.storage import InMemoryStorage, StorageError


def _run_cli_session(
    commands: List[str],
    monkeypatch: pytest.MonkeyPatch,
    service: StudyAgentService,
) -> None:
    """Вспомогательный запуск цикла CLI с заданной последовательностью ввода."""
    iterator = iter(commands)
    monkeypatch.setattr("builtins.input", lambda _prompt="": next(iterator))
    cli = StudyCLI(service)
    cli.run()


def test_cli_interactive_workflow(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Проверка основных команд в интерактивном цикле CLI."""
    service = StudyAgentService(InMemoryStorage())
    commands = [
        "   ",
        "help",
        "list",
        'add "Матан" "Номера 1-5" "2026-11-25 18:00"',
        "list",
        "status 1 in_progress",
        "done 1",
        "list done",
        "exit",
    ]

    _run_cli_session(commands, monkeypatch, service)
    output = capsys.readouterr().out

    assert "Список команд:" in output
    assert "Список заданий пуст." in output
    assert "успешно сохранено!" in output
    assert "Статус задания #1 изменен на 'in_progress'." in output
    assert "отмечено как выполненное!" in output
    assert "Найдено заданий: 1" in output
    assert "Штатное завершение работы" in output


def test_cli_handles_eof_and_keyboard_interrupt(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Проверка штатного выхода при EOF и Ctrl+C."""
    service = StudyAgentService(InMemoryStorage())

    def raise_eof(_prompt: str = "") -> str:
        raise EOFError

    monkeypatch.setattr("builtins.input", raise_eof)
    StudyCLI(service).run()
    assert "Принудительное завершение" in capsys.readouterr().out

    def raise_interrupt(_prompt: str = "") -> str:
        raise KeyboardInterrupt

    monkeypatch.setattr("builtins.input", raise_interrupt)
    StudyCLI(service).run()
    assert "Принудительное завершение" in capsys.readouterr().out


@pytest.mark.parametrize(
    ("command", "expected_text"),
    [
        ("unknown 1", "Неизвестная команда"),
        ('add "Незакрытая кавычка', "Ошибка разбора ввода"),
        ("a" * (MAX_INPUT_LENGTH + 1), "Превышена максимальная длина команды"),
        ("help extra", "не принимает аргументов"),
        ("exit now", "не принимает аргументов"),
        ("add Матан ДЗ", "Недостаточно аргументов"),
        ('add Матан ДЗ "2026-11-25 18:00" лишнее_слово', "Слишком много аргументов"),
        ("list new extra", "Слишком много аргументов"),
        ("list archive", "Неверный статус"),
        ("done", "Недостаточно аргументов"),
        ("done 1 2", "Слишком много аргументов"),
        ("done abc", "должен быть целым числом"),
        ("done 0", "положительным целым числом"),
        ("done -3", "положительным целым числом"),
        ("done 99", "Задание с ID #99 не найдено"),
        ("status 1", "Недостаточно аргументов"),
        ("status 1 done extra", "Слишком много аргументов"),
        ("status abc done", "должен быть целым числом"),
        ("status 0 done", "положительным целым числом"),
        ("status 1 archive", "Некорректный статус"),
    ],
)
def test_cli_invalid_inputs_do_not_crash(
    command: str,
    expected_text: str,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Любые ошибки пользовательского ввода выводят сообщение и не прерывают цикл."""
    service = StudyAgentService(InMemoryStorage())
    _run_cli_session([command, "quit"], monkeypatch, service)
    output = capsys.readouterr().out

    assert expected_text in output
    assert "Штатное завершение работы" in output


def test_cli_handles_empty_tokens_and_storage_and_unexpected_errors(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Проверка перехвата StorageError и непредвиденных сбоев внутри цикла."""
    service = StudyAgentService(InMemoryStorage())
    cli = StudyCLI(service)

    # Имитируем пустой список токенов от shlex.split
    monkeypatch.setattr("study_agent.cli.shlex.split", lambda _raw: [])
    cli._handle_command("   ")

    # Возвращаем обычный shlex.split и имитируем StorageError из сервиса
    monkeypatch.undo()

    def raise_storage_error(*_args: object, **_kwargs: object) -> None:
        raise StorageError("Диск недоступен")

    monkeypatch.setattr(service, "add_task", raise_storage_error)
    cli._handle_command('add "Матан" "ДЗ" "2026-11-25 18:00"')
    assert "[Ошибка хранилища]: Диск недоступен" in capsys.readouterr().out

    def raise_unexpected(*_args: object, **_kwargs: object) -> None:
        raise RuntimeError("Сбой памяти")

    monkeypatch.setattr(service, "list_tasks", raise_unexpected)
    cli._handle_command("list")
    assert "[Непредвиденная ошибка]: Сбой памяти" in capsys.readouterr().out
