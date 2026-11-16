"""Тесты точки входа и конфигурации пути хранилища."""

from pathlib import Path
import pytest
import main as app_main
from study_agent.storage import DEFAULT_STORAGE_PATH


def test_resolve_storage_path_priority(monkeypatch: pytest.MonkeyPatch) -> None:
    """Приоритет: аргумент CLI -> переменная окружения -> путь по умолчанию."""
    monkeypatch.delenv(app_main.STORAGE_ENV_VAR, raising=False)
    assert app_main.resolve_storage_path() == DEFAULT_STORAGE_PATH

    monkeypatch.setenv(app_main.STORAGE_ENV_VAR, "custom/env_tasks.json")
    assert app_main.resolve_storage_path() == Path("custom/env_tasks.json")
    assert app_main.resolve_storage_path("cli/tasks.json") == Path("cli/tasks.json")


def test_main_runs_and_persists_with_cli_storage_arg(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Запуск main с --storage создает файл состояния и сохраняет задачи."""
    storage_file = tmp_path / "agent.json"
    commands = iter(['add "Физика" "Лаба 1" "2026-12-01 10:00"', "exit"])
    monkeypatch.setattr("builtins.input", lambda _prompt="": next(commands))

    exit_code = app_main.main(["--storage", str(storage_file)])
    output = capsys.readouterr().out

    assert exit_code == 0
    assert storage_file.exists()
    assert "Задание #1 по предмету 'Физика' успешно сохранено!" in output


def test_main_returns_error_code_on_corrupted_storage(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """При поврежденном файле хранилища main возвращает код 1 без падения."""
    storage_file = tmp_path / "broken.json"
    storage_file.write_text("{broken", encoding="utf-8")

    exit_code = app_main.main(["--storage", str(storage_file)])
    err_output = capsys.readouterr().err

    assert exit_code == 1
    assert "[Ошибка хранилища]:" in err_output
