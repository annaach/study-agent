"""Точка входа для запуска консольного прототипа Study-agent."""

import argparse
import os
from pathlib import Path
import sys
from typing import Callable, Optional, Sequence
from study_agent.cli import StudyCLI
from study_agent.service import StudyAgentService
from study_agent.storage import (
    DEFAULT_STORAGE_PATH,
    JsonFileStorage,
    StorageError,
)

STORAGE_ENV_VAR = "STUDY_AGENT_STORAGE_PATH"


def resolve_storage_path(cli_storage: Optional[str] = None) -> Path:
    """Определить путь к файлу хранилища (аргумент CLI -> env -> по умолчанию)."""
    if cli_storage:
        return Path(cli_storage)
    env_path = os.environ.get(STORAGE_ENV_VAR, "").strip()
    if env_path:
        return Path(env_path)
    return DEFAULT_STORAGE_PATH


def parse_args(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    """Разобрать аргументы командной строки запуска агента."""
    parser = argparse.ArgumentParser(
        description="Study-agent — консольный агент для контроля учебных заданий."
    )
    parser.add_argument(
        "--storage",
        type=str,
        default=None,
        help=(
            "Путь к JSON-файлу хранилища "
            f"(по умолчанию используется {STORAGE_ENV_VAR} или {DEFAULT_STORAGE_PATH})."
        ),
    )
    return parser.parse_args(argv)


def init_storage(cli_storage: Optional[str] = None) -> Optional[JsonFileStorage]:
    """Определить путь и инициализировать файловое хранилище."""
    storage_path = resolve_storage_path(cli_storage)
    try:
        return JsonFileStorage(file_path=storage_path)
    except StorageError as exc:
        print(f"[Ошибка хранилища]: {exc}", file=sys.stderr)
        return None


def run_cli(storage: JsonFileStorage) -> int:  # pragma: no cover
    """Создать сервис и запустить консольный интерфейс."""
    service = StudyAgentService(storage=storage)
    cli = StudyCLI(service=service)
    cli.run()
    return 0


def load_dotenv_file(env_path: Path = Path(".env")) -> None:
    """Загрузить переменные из .env, если файл существует (без перезаписи)."""
    if not env_path.is_file():
        return
    try:
        lines = env_path.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError) as exc:
        print(
            f"[Ошибка настроек]: Не удалось прочитать '{env_path}' "
            f"в кодировке UTF-8: {exc}"
        )
        return
    for raw_line in lines:
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key:
            os.environ.setdefault(key, value)


def main(
    argv: Optional[Sequence[str]] = None,
    runner: Optional[Callable[[JsonFileStorage], int]] = None,
) -> int:
    """Инициализация хранилища и запуск приложения."""
    load_dotenv_file()
    args = parse_args(argv)
    storage = init_storage(args.storage)
    if storage is None:
        return 1

    launch = runner if runner is not None else run_cli
    return launch(storage)


if __name__ == "__main__":  # pragma: no cover
    try:
        sys.exit(main())
    except Exception as exc:  # pylint: disable=broad-except
        print(f"Критическая ошибка запуска: {exc}", file=sys.stderr)
        sys.exit(1)
