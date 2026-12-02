import shutil
from collections.abc import Iterator
from pathlib import Path

import pytest
from django.core.management import call_command
from django.test import override_settings

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(autouse=True)
def tracker_data(db: None) -> None:
    """Каждый тест получает свежую тестовую базу с данными проекта.

    Таблицы создаются миграциями, затем из fixtures/tracker.json
    загружаются два студента, два курса, девять тем, три записи
    о прогрессе и шесть отметок о прохождении. После теста изменения
    откатываются, настоящая база db.sqlite3 не затрагивается.
    """
    call_command("loaddata", "tracker.json", verbosity=0)


@pytest.fixture
def temp_data_dir(tmp_path: Path) -> Iterator[Path]:
    """Копия JSON-файлов для тестов консольной версии (ПР1–ПР3)."""
    data_dir = tmp_path / "data"
    shutil.copytree(
        ROOT / "data",
        data_dir,
        ignore=shutil.ignore_patterns("*.sqlite"),
    )
    with override_settings(DATA_DIR=data_dir):
        yield data_dir
