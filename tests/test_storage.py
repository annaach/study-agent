"""Тесты слоя хранения (InMemoryStorage и JsonFileStorage)."""

from datetime import datetime
import json
from pathlib import Path
import pytest
from study_agent.models import Task, TaskStatus
from study_agent.storage import InMemoryStorage, JsonFileStorage, StorageError


def _make_task(
    task_id: int = 0,
    subject: str = "Информатика",
    description: str = "Лабораторная работа № 3",
    status: TaskStatus = TaskStatus.NEW,
) -> Task:
    """Вспомогательная фабрика тестовых задач."""
    return Task(
        id=task_id,
        subject=subject,
        description=description,
        deadline=datetime(2026, 11, 28, 18, 0),
        status=status,
    )


def test_in_memory_storage_save_update_and_get() -> None:
    """Проверка базовых операций InMemoryStorage."""
    storage = InMemoryStorage()
    saved = storage.save(_make_task())

    assert saved.id == 1
    assert storage.get_by_id(999) is None

    loaded = storage.get_by_id(1)
    assert loaded is not None
    assert loaded.subject == "Информатика"

    loaded.status = TaskStatus.DONE
    storage.save(loaded)

    all_tasks = storage.get_all()
    assert len(all_tasks) == 1
    assert all_tasks[0].status == TaskStatus.DONE


def test_json_storage_first_run_without_file(tmp_path: Path) -> None:
    """Первый запуск без файла должен начинаться с пустого состояния."""
    storage_file = tmp_path / "nested" / "tasks.json"
    storage = JsonFileStorage(storage_file)

    assert storage.file_path == storage_file
    assert storage.get_all() == []
    assert not storage_file.exists()


def test_json_storage_persists_across_restarts(tmp_path: Path) -> None:
    """Добавленные записи и изменения сохраняются после перезапуска."""
    storage_file = tmp_path / "tasks.json"

    first_run = JsonFileStorage(storage_file)
    task1 = first_run.save(_make_task(subject="Матан", description="Номер 10"))
    task2 = first_run.save(_make_task(subject="Физика", description="Отчет"))
    assert task1.id == 1
    assert task2.id == 2

    # Симулируем перезапуск приложения и изменение только второй задачи
    second_run = JsonFileStorage(storage_file)
    restored_tasks = {t.id: t for t in second_run.get_all()}
    assert set(restored_tasks.keys()) == {1, 2}

    task2_loaded = second_run.get_by_id(2)
    assert task2_loaded is not None
    task2_loaded.status = TaskStatus.DONE
    second_run.save(task2_loaded)

    # Повторный перезапуск: проверяем, что #2 обновилась, #1 не изменилась,
    # а новая задача получает следующий ID (#3)
    third_run = JsonFileStorage(storage_file)
    t1_after = third_run.get_by_id(1)
    t2_after = third_run.get_by_id(2)
    assert t1_after is not None and t1_after.status == TaskStatus.NEW
    assert t2_after is not None and t2_after.status == TaskStatus.DONE
    assert third_run.get_by_id(999) is None

    task3 = third_run.save(_make_task(subject="История", description="Эссе"))
    assert task3.id == 3


def test_json_storage_rejects_directory_path(tmp_path: Path) -> None:
    """Ошибка хранилища, если путь указывает на каталог вместо файла."""
    with pytest.raises(StorageError, match="каталог"):
        JsonFileStorage(tmp_path)


def test_json_storage_rejects_corrupted_json(tmp_path: Path) -> None:
    """Ошибка загрузки при синтаксически поврежденном JSON."""
    storage_file = tmp_path / "tasks.json"
    storage_file.write_text("{broken json", encoding="utf-8")

    with pytest.raises(StorageError, match="поврежден"):
        JsonFileStorage(storage_file)


@pytest.mark.parametrize(
    "payload",
    [
        [],
        {"next_id": 1},
        {"next_id": 1, "tasks": "not_a_list"},
        {"next_id": 0, "tasks": []},
        {"next_id": True, "tasks": []},
        {"next_id": 1, "tasks": ["bad_item"]},
        {
            "next_id": 1,
            "tasks": [
                {
                    "id": 1,
                    "subject": "Матан",
                    "description": "ДЗ",
                    "deadline": "wrong-date",
                    "status": "new",
                }
            ],
        },
        {
            "next_id": 3,
            "tasks": [
                {
                    "id": 1,
                    "subject": "Матан",
                    "description": "ДЗ 1",
                    "deadline": "2026-11-28 18:00",
                    "status": "new",
                },
                {
                    "id": 1,
                    "subject": "Физика",
                    "description": "ДЗ 2",
                    "deadline": "2026-11-29 18:00",
                    "status": "done",
                },
            ],
        },
    ],
)
def test_json_storage_rejects_invalid_schema(tmp_path: Path, payload: object) -> None:
    """Ошибка загрузки при нарушении структуры данных в JSON-файле."""
    storage_file = tmp_path / "tasks.json"
    storage_file.write_text(json.dumps(payload), encoding="utf-8")

    with pytest.raises(StorageError):
        JsonFileStorage(storage_file)


def test_json_storage_handles_read_os_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Ошибка чтения файла должна оборачиваться в StorageError."""
    storage_file = tmp_path / "tasks.json"
    storage_file.write_text('{"next_id": 1, "tasks": []}', encoding="utf-8")

    def failing_open(*args: object, **kwargs: object) -> object:
        raise OSError("Нет прав на чтение")

    monkeypatch.setattr(Path, "open", failing_open)

    with pytest.raises(StorageError, match="Не удалось прочитать"):
        JsonFileStorage(storage_file)


def test_json_storage_handles_write_os_error_without_corrupting_memory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Сбой записи на диск вызывает StorageError и не портит состояние."""
    storage_file = tmp_path / "tasks.json"
    storage = JsonFileStorage(storage_file)
    storage.save(_make_task(subject="Исходная"))

    def failing_replace(src: object, dst: object) -> None:
        raise OSError("Диск переполнен")

    monkeypatch.setattr("study_agent.storage.os.replace", failing_replace)

    with pytest.raises(StorageError, match="Не удалось сохранить"):
        storage.save(_make_task(subject="Неудачная"))

    # В памяти и на диске осталась только исходная запись
    assert len(storage.get_all()) == 1
    assert storage.get_all()[0].subject == "Исходная"
    assert not list(tmp_path.glob("*.tmp"))


def test_json_storage_rejects_invalid_utf8_bytes(tmp_path: Path) -> None:
    """Ошибка загрузки, если файл нельзя прочитать как UTF-8."""
    storage_file = tmp_path / "broken.json"
    storage_file.write_bytes(b"\xff")

    with pytest.raises(StorageError, match="UTF-8"):
        JsonFileStorage(storage_file)
