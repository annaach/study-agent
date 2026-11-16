"""Сервисный слой с бизнес-логикой учебного агента."""

from datetime import datetime
from typing import List, Optional
from study_agent.models import Task, TaskStatus
from study_agent.storage import TaskStorage

# Формат дедлайна: Год-Месяц-День Часы:Минуты
DATETIME_FORMAT = "%Y-%m-%d %H:%M"
MAX_SUBJECT_LENGTH = 100
MAX_DESCRIPTION_LENGTH = 500


class StudyServiceError(Exception):
    """Базовое исключение для ошибок бизнес-логики."""


class TaskNotFoundError(StudyServiceError):
    """Исключение, если задание с указанным ID не найдено."""


class StudyAgentService:
    """Сервис управления учебными задачами."""

    def __init__(self, storage: TaskStorage) -> None:
        self._storage = storage

    def add_task(self, subject: str, description: str, deadline_str: str) -> Task:
        """Операция 1: Валидация полей и добавление нового задания."""
        subject_clean = subject.strip()
        description_clean = description.strip()

        if not subject_clean:
            raise ValueError("Название предмета не может быть пустым.")
        if len(subject_clean) > MAX_SUBJECT_LENGTH:
            raise ValueError(
                f"Название предмета слишком длинное "
                f"(максимум {MAX_SUBJECT_LENGTH} символов)."
            )

        if not description_clean:
            raise ValueError("Описание задания не может быть пустым.")
        if len(description_clean) > MAX_DESCRIPTION_LENGTH:
            raise ValueError(
                f"Описание задания слишком длинное "
                f"(максимум {MAX_DESCRIPTION_LENGTH} символов)."
            )

        try:
            deadline = datetime.strptime(deadline_str.strip(), DATETIME_FORMAT)
        except ValueError as exc:
            raise ValueError(
                "Неверный формат дедлайна. Ожидается: 'ГГГГ-ММ-ДД ЧЧ:ММ' "
                "(например, 2026-10-25 18:00)."
            ) from exc

        task = Task(
            id=0,
            subject=subject_clean,
            description=description_clean,
            deadline=deadline,
            status=TaskStatus.NEW,
        )
        return self._storage.save(task)

    def list_tasks(self, status_filter: Optional[TaskStatus] = None) -> List[Task]:
        """Операция 2: Получение задач с сортировкой по ближайшему дедлайну."""
        tasks = self._storage.get_all()
        if status_filter:
            tasks = [t for t in tasks if t.status == status_filter]
        return sorted(tasks, key=lambda t: t.deadline)

    def set_task_status(self, task_id: int, new_status: TaskStatus) -> Task:
        """Операция 3: Изменение статуса задания (включая отметку о сдаче)."""
        task = self._storage.get_by_id(task_id)
        if not task:
            raise TaskNotFoundError(f"Задание с ID #{task_id} не найдено.")

        task.status = new_status
        return self._storage.save(task)
