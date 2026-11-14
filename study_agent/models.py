"""Доменные модели сущностей учебного агента."""

from dataclasses import dataclass
from datetime import datetime
from enum import Enum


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
