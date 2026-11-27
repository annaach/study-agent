"""Тесты сервисного слоя бизнес-логики."""

from pathlib import Path
import pytest
from study_agent.models import TaskStatus
from study_agent.service import (
    MAX_DESCRIPTION_LENGTH,
    MAX_SUBJECT_LENGTH,
    StudyAgentService,
    TaskNotFoundError,
)
from study_agent.storage import InMemoryStorage, JsonFileStorage


def test_add_task_trims_whitespace_and_sets_new_status() -> None:
    """Успешное добавление задачи с очисткой пробелов по краям."""
    service = StudyAgentService(InMemoryStorage())
    task = service.add_task("  Матан  ", "  Решить № 1-5  ", "2026-11-25 18:00")

    assert task.id == 1
    assert task.subject == "Матан"
    assert task.description == "Решить № 1-5"
    assert task.status == TaskStatus.NEW


@pytest.mark.parametrize(
    ("subject", "description", "deadline", "error_fragment"),
    [
        ("   ", "Описание", "2026-11-25 18:00", "предмета не может быть пустым"),
        (
            "А" * (MAX_SUBJECT_LENGTH + 1),
            "Описание",
            "2026-11-25 18:00",
            "слишком длинное",
        ),
        ("Предмет", "  ", "2026-11-25 18:00", "Описание задания не может быть пустым"),
        (
            "Предмет",
            "Б" * (MAX_DESCRIPTION_LENGTH + 1),
            "2026-11-25 18:00",
            "слишком длинное",
        ),
        ("Предмет", "Описание", "2026/11/25", "Неверный формат дедлайна"),
    ],
)
def test_add_task_validation_errors(
    subject: str, description: str, deadline: str, error_fragment: str
) -> None:
    """Проверка всех правил валидации при создании задания."""
    service = StudyAgentService(InMemoryStorage())

    with pytest.raises(ValueError, match=error_fragment):
        service.add_task(subject, description, deadline)


def test_list_tasks_sorted_and_filtered() -> None:
    """Список сортируется по ближайшему дедлайну и фильтруется по статусу."""
    service = StudyAgentService(InMemoryStorage())
    t1 = service.add_task("Позднее", "Задача 1", "2026-12-10 18:00")
    t2 = service.add_task("Раннее", "Задача 2", "2026-11-20 10:00")
    service.set_task_status(t1.id, TaskStatus.DONE)

    all_tasks = service.list_tasks()
    assert [t.id for t in all_tasks] == [t2.id, t1.id]

    done_tasks = service.list_tasks(status_filter=TaskStatus.DONE)
    assert [t.id for t in done_tasks] == [t1.id]


def test_set_task_status_not_found() -> None:
    """Попытка изменить несуществующее задание вызывает TaskNotFoundError."""
    service = StudyAgentService(InMemoryStorage())

    with pytest.raises(TaskNotFoundError, match="ID #42"):
        service.set_task_status(42, TaskStatus.DONE)


def test_service_regression_restart_preserves_other_tasks(tmp_path: Path) -> None:
    """Регрессионный тест: обновление одной записи не портит остальные."""
    storage_file = tmp_path / "tasks.json"

    service1 = StudyAgentService(JsonFileStorage(storage_file))
    first = service1.add_task("Алгебра", "Матрицы", "2026-11-21 12:00")
    second = service1.add_task("ИТ", "Лаба 3", "2026-11-22 15:00")
    service1.set_task_status(second.id, TaskStatus.IN_PROGRESS)

    # Перезапускаем сервис с новым экземпляром хранилища
    service2 = StudyAgentService(JsonFileStorage(storage_file))
    tasks = service2.list_tasks()

    assert len(tasks) == 2
    assert tasks[0].id == first.id
    assert tasks[0].subject == "Алгебра"
    assert tasks[0].status == TaskStatus.NEW
    assert tasks[1].id == second.id
    assert tasks[1].status == TaskStatus.IN_PROGRESS
