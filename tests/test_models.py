"""Тесты доменных моделей и их сериализации."""

from datetime import datetime
import pytest
from study_agent.models import STORAGE_DATETIME_FORMAT, Task, TaskStatus


def test_task_to_dict_formats_display_fields() -> None:
    """Проверка преобразования задачи в словарь для отображения."""
    task = Task(
        id=1,
        subject="Математика",
        description="Решить задачи 1-5",
        deadline=datetime(2026, 11, 25, 18, 0),
        status=TaskStatus.IN_PROGRESS,
    )

    assert task.to_dict() == {
        "id": 1,
        "subject": "Математика",
        "description": "Решить задачи 1-5",
        "deadline": "25.11.2026 18:00",
        "status": "in_progress",
    }


def test_task_storage_round_trip() -> None:
    """Проверка сохранения в формат хранилища и восстановления обратно."""
    original = Task(
        id=3,
        subject="Физика",
        description="Лабораторная работа № 2",
        deadline=datetime(2026, 12, 1, 14, 30),
        status=TaskStatus.DONE,
    )

    payload = original.to_storage_dict()
    assert payload["deadline"] == original.deadline.strftime(STORAGE_DATETIME_FORMAT)

    restored = Task.from_storage_dict(payload)
    assert restored == original


@pytest.mark.parametrize(
    "bad_payload",
    [
        {"id": 1, "subject": "Матан"},
        {
            "id": True,
            "subject": "Матан",
            "description": "ДЗ",
            "deadline": "2026-11-25 18:00",
            "status": "new",
        },
        {
            "id": 0,
            "subject": "Матан",
            "description": "ДЗ",
            "deadline": "2026-11-25 18:00",
            "status": "new",
        },
        {
            "id": 1,
            "subject": "   ",
            "description": "ДЗ",
            "deadline": "2026-11-25 18:00",
            "status": "new",
        },
        {
            "id": 1,
            "subject": "Матан",
            "description": "",
            "deadline": "2026-11-25 18:00",
            "status": "new",
        },
        {
            "id": 1,
            "subject": "Матан",
            "description": "ДЗ",
            "deadline": 12345,
            "status": "new",
        },
        {
            "id": 1,
            "subject": "Матан",
            "description": "ДЗ",
            "deadline": "25.11.2026 18:00",
            "status": "new",
        },
        {
            "id": 1,
            "subject": "Матан",
            "description": "ДЗ",
            "deadline": "2026-11-25 18:00",
            "status": 100,
        },
        {
            "id": 1,
            "subject": "Матан",
            "description": "ДЗ",
            "deadline": "2026-11-25 18:00",
            "status": "archived",
        },
    ],
)
def test_task_from_storage_dict_rejects_invalid_data(bad_payload: dict) -> None:
    """Проверка отклонения некорректных записей при чтении из хранилища."""
    with pytest.raises(ValueError):
        Task.from_storage_dict(bad_payload)
