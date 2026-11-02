"""Слой хранения состояния приложения в оперативной памяти."""

from typing import Dict, List, Optional
from study_agent.models import Task


class InMemoryStorage:
    """Хранилище учебных заданий в памяти приложения."""

    def __init__(self) -> None:
        self._tasks: Dict[int, Task] = {}
        self._next_id: int = 1

    def save(self, task: Task) -> Task:
        """Сохранить новое или обновленное задание."""
        if task.id is None or task.id == 0:
            task.id = self._next_id
            self._next_id += 1
        self._tasks[task.id] = task
        return task

    def get_by_id(self, task_id: int) -> Optional[Task]:
        """Получить задание по его идентификатору."""
        return self._tasks.get(task_id)

    def get_all(self) -> List[Task]:
        """Получить список всех сохраненных заданий."""
        return list(self._tasks.values())
