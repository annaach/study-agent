"""Слой хранения состояния приложения (в памяти и в JSON-файле)."""

from dataclasses import replace
import json
import os
from pathlib import Path
import tempfile
from typing import Dict, List, Optional, Protocol, Union
from study_agent.models import Task

DEFAULT_STORAGE_PATH = Path("data") / "tasks.json"


class StorageError(Exception):
    """Исключение при ошибках чтения, записи или формата хранилища."""


class TaskStorage(Protocol):
    """Интерфейс хранилища учебных заданий."""

    def save(self, task: Task) -> Task:
        """Сохранить новое или обновленное задание."""

    def get_by_id(self, task_id: int) -> Optional[Task]:
        """Получить задание по идентификатору."""

    def get_all(self) -> List[Task]:
        """Получить список всех сохраненных заданий."""


class InMemoryStorage:
    """Хранилище учебных заданий в оперативной памяти."""

    def __init__(self) -> None:
        self._tasks: Dict[int, Task] = {}
        self._next_id: int = 1

    def save(self, task: Task) -> Task:
        """Сохранить новое или обновленное задание."""
        if task.id is None or task.id == 0:
            saved_task = replace(task, id=self._next_id)
            self._next_id += 1
        else:
            saved_task = replace(task)
        self._tasks[saved_task.id] = saved_task
        return replace(saved_task)

    def get_by_id(self, task_id: int) -> Optional[Task]:
        """Получить задание по его идентификатору."""
        task = self._tasks.get(task_id)
        return replace(task) if task is not None else None

    def get_all(self) -> List[Task]:
        """Получить список всех сохраненных заданий."""
        return [replace(task) for task in self._tasks.values()]


class JsonFileStorage:
    """Постоянное хранилище учебных заданий в JSON-файле."""

    def __init__(self, file_path: Union[str, Path] = DEFAULT_STORAGE_PATH) -> None:
        self._file_path = Path(file_path)
        self._tasks: Dict[int, Task] = {}
        self._next_id: int = 1
        self.load()

    @property
    def file_path(self) -> Path:
        """Путь к файлу хранилища."""
        return self._file_path

    def load(self) -> None:
        """Загрузить состояние из файла (если файла нет — начать с пустого)."""
        if not self._file_path.exists():
            self._tasks = {}
            self._next_id = 1
            return

        if self._file_path.is_dir():
            raise StorageError(
                f"Путь к хранилищу указывает на каталог: '{self._file_path}'."
            )

        try:
            with self._file_path.open("r", encoding="utf-8") as file:
                raw_data = json.load(file)
        except json.JSONDecodeError as exc:
            raise StorageError(
                f"Файл хранилища '{self._file_path}' поврежден " f"(ошибка JSON): {exc}"
            ) from exc
        except UnicodeDecodeError as exc:
            raise StorageError(
                f"Файл хранилища '{self._file_path}' не удалось прочитать "
                f"как UTF-8: {exc}"
            ) from exc
        except OSError as exc:
            raise StorageError(
                f"Не удалось прочитать файл хранилища " f"'{self._file_path}': {exc}"
            ) from exc

        if not isinstance(raw_data, dict):
            raise StorageError(
                "Некорректная структура хранилища: ожидался JSON-объект."
            )

        if "tasks" not in raw_data or not isinstance(raw_data["tasks"], list):
            raise StorageError(
                "Некорректная структура хранилища: отсутствует список 'tasks'."
            )

        next_id = raw_data.get("next_id", 1)
        if not isinstance(next_id, int) or isinstance(next_id, bool) or next_id < 1:
            raise StorageError(
                f"Некорректное значение 'next_id' в хранилище: {next_id!r}"
            )

        loaded_tasks: Dict[int, Task] = {}
        for index, item in enumerate(raw_data["tasks"]):
            if not isinstance(item, dict):
                raise StorageError(
                    f"Элемент #{index} в списке 'tasks' должен быть объектом."
                )
            try:
                task = Task.from_storage_dict(item)
            except ValueError as exc:
                raise StorageError(
                    f"Ошибка в записи #{index} хранилища: {exc}"
                ) from exc

            if task.id in loaded_tasks:
                raise StorageError(
                    f"Обнаружен дублирующийся ID задания в хранилище: #{task.id}"
                )
            loaded_tasks[task.id] = task

        max_existing_id = max(loaded_tasks.keys(), default=0)
        self._tasks = loaded_tasks
        self._next_id = max(next_id, max_existing_id + 1)

    def save(self, task: Task) -> Task:
        """Сохранить задание в памяти и зафиксировать состояние на диске."""
        updated_tasks = dict(self._tasks)
        next_id = self._next_id

        if task.id is None or task.id == 0:
            saved_task = replace(task, id=next_id)
            next_id += 1
        else:
            saved_task = replace(task)

        updated_tasks[saved_task.id] = saved_task
        self._persist(updated_tasks, next_id)

        self._tasks = updated_tasks
        self._next_id = next_id
        return replace(saved_task)

    def get_by_id(self, task_id: int) -> Optional[Task]:
        """Получить задание по его идентификатору."""
        task = self._tasks.get(task_id)
        return replace(task) if task is not None else None

    def get_all(self) -> List[Task]:
        """Получить список всех сохраненных заданий."""
        return [replace(task) for task in self._tasks.values()]

    def _persist(self, tasks: Dict[int, Task], next_id: int) -> None:
        """Атомарно записать текущее состояние в JSON-файл."""
        payload = {
            "next_id": next_id,
            "tasks": [
                task.to_storage_dict()
                for task in sorted(tasks.values(), key=lambda item: item.id)
            ],
        }
        tmp_path: Optional[Path] = None
        try:
            self._file_path.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                dir=self._file_path.parent,
                prefix=f".{self._file_path.stem}_",
                suffix=".tmp",
                delete=False,
            ) as tmp_file:
                tmp_path = Path(tmp_file.name)
                json.dump(payload, tmp_file, ensure_ascii=False, indent=2)
                tmp_file.write("\n")
                tmp_file.flush()
            os.replace(tmp_path, self._file_path)
        except OSError as exc:
            if tmp_path is not None and tmp_path.exists():
                tmp_path.unlink(missing_ok=True)
            raise StorageError(
                f"Не удалось сохранить состояние в '{self._file_path}': {exc}"
            ) from exc
