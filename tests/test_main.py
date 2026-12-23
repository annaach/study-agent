"""Тесты точки входа и конфигурации пути хранилища."""

from pathlib import Path
import pytest
import main as app_main
import os
from study_agent.storage import DEFAULT_STORAGE_PATH, JsonFileStorage


def test_resolve_storage_path_priority(monkeypatch: pytest.MonkeyPatch) -> None:
    """Приоритет: аргумент CLI -> переменная окружения -> путь по умолчанию."""
    monkeypatch.delenv(app_main.STORAGE_ENV_VAR, raising=False)
    assert app_main.resolve_storage_path() == DEFAULT_STORAGE_PATH

    monkeypatch.setenv(app_main.STORAGE_ENV_VAR, "custom/env_tasks.json")
    assert app_main.resolve_storage_path() == Path("custom/env_tasks.json")
    assert app_main.resolve_storage_path("cli/tasks.json") == Path("cli/tasks.json")


def test_init_storage_and_main_with_cli_storage_arg(tmp_path: Path) -> None:
    """Инициализация хранилища и запуск main с --storage."""
    storage_file = tmp_path / "agent.json"
    captured_paths: list[Path] = []

    def fake_runner(storage: JsonFileStorage) -> int:
        captured_paths.append(storage.file_path)
        return 0

    exit_code = app_main.main(["--storage", str(storage_file)], runner=fake_runner)

    assert exit_code == 0
    assert captured_paths == [storage_file]
    assert isinstance(app_main.init_storage(str(storage_file)), JsonFileStorage)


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


def test_main_returns_error_code_on_non_utf8_storage(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """При не-UTF-8 файле main выводит [Ошибка хранилища] и возвращает код 1."""
    storage_file = tmp_path / "broken.json"
    storage_file.write_bytes(b"\xff")

    exit_code = app_main.main(["--storage", str(storage_file)])
    err_output = capsys.readouterr().err

    assert exit_code == 1
    assert "[Ошибка хранилища]:" in err_output
    assert "UTF-8" in err_output
    assert storage_file.read_bytes() == b"\xff"


def test_load_dotenv_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Чтение .env загружает переменные и не перезаписывает уже заданные."""
    env_file = tmp_path / ".env"
    env_file.write_text(
        'LLM_MODEL="model-from-file"\nLLM_API_KEY=file-key\n',
        encoding="utf-8",
    )
    monkeypatch.setenv("LLM_MODEL", "model-from-env")
    monkeypatch.delenv("LLM_API_KEY", raising=False)

    app_main.load_dotenv_file(env_file)

    assert os.environ["LLM_MODEL"] == "model-from-env"
    assert os.environ["LLM_API_KEY"] == "file-key"


def test_load_dotenv_file_invalid_utf8(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Некорректная кодировка .env выводит сообщение и не роняет запуск."""
    broken_env = tmp_path / ".env"
    broken_env.write_bytes(b"\xff")

    app_main.load_dotenv_file(broken_env)

    assert "UTF-8" in capsys.readouterr().out
