"""Доменные модели сущностей учебного агента."""

from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from typing import Any, Dict

STORAGE_DATETIME_FORMAT = "%Y-%m-%d %H:%M"


class TaskStatus(str, Enum):
    """Возможные статусы учебного задания."""

    NEW = "new"
    IN_PROGRESS = "in_progress"
    DONE = "done"


@dataclass
class Task:
    """Сущность учебного задания."""

    id: int
    subject: str
    description: str
    deadline: datetime
    status: TaskStatus = TaskStatus.NEW

    def to_dict(self) -> dict:
        """Преобразование сущности в словарь для удобного отображения."""
        return {
            "id": self.id,
            "subject": self.subject,
            "description": self.description,
            "deadline": self.deadline.strftime("%d.%m.%Y %H:%M"),
            "status": self.status.value,
        }

    def to_storage_dict(self) -> Dict[str, Any]:
        """Преобразование сущности в словарь для сохранения в JSON."""
        return {
            "id": self.id,
            "subject": self.subject,
            "description": self.description,
            "deadline": self.deadline.strftime(STORAGE_DATETIME_FORMAT),
            "status": self.status.value,
        }

    @classmethod
    def from_storage_dict(cls, data: Dict[str, Any]) -> "Task":
        """Восстановление сущности из словаря с валидацией полей."""
        required_keys = {"id", "subject", "description", "deadline", "status"}
        if not required_keys.issubset(data.keys()):
            missing = ", ".join(sorted(required_keys - set(data.keys())))
            raise ValueError(f"В записи задания отсутствуют поля: {missing}")

        task_id = data["id"]
        if not isinstance(task_id, int) or isinstance(task_id, bool) or task_id <= 0:
            raise ValueError(f"Некорректный ID задания в хранилище: {task_id!r}")

        subject = data["subject"]
        description = data["description"]
        if not isinstance(subject, str) or not subject.strip():
            raise ValueError("Некорректное название предмета в хранилище.")
        if not isinstance(description, str) or not description.strip():
            raise ValueError("Некорректное описание задания в хранилище.")

        deadline_raw = data["deadline"]
        if not isinstance(deadline_raw, str):
            raise ValueError("Некорректный тип даты дедлайна в хранилище.")
        deadline = datetime.strptime(deadline_raw, STORAGE_DATETIME_FORMAT)

        status_raw = data["status"]
        if not isinstance(status_raw, str):
            raise ValueError("Некорректный тип статуса в хранилище.")
        status = TaskStatus(status_raw)

        return cls(
            id=task_id,
            subject=subject.strip(),
            description=description.strip(),
            deadline=deadline,
            status=status,
        )
