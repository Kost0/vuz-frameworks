import shutil
from collections.abc import Iterator
from pathlib import Path

import pytest
from django.test import override_settings

from db import database
from db.database import connect, create_schema
from db.import_json import import_all

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(autouse=True)
def temp_data_dir(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[Path]:
    """Тесты работают с копией JSON и со свежей временной базой SQLite.

    База создаётся заново из sql/schema.sql и переносом данных из JSON
    (так же, как `python -m db.import_json`), поэтому настоящие файлы
    data/*.json и data/tracker.sqlite тестами не затрагиваются.
    """
    data_dir = tmp_path / "data"
    shutil.copytree(
        ROOT / "data",
        data_dir,
        ignore=shutil.ignore_patterns("*.sqlite"),
    )
    db_path = data_dir / "tracker.sqlite"
    monkeypatch.setattr(database, "DB_PATH", db_path)
    with connect() as conn:
        create_schema(conn)
        import_all(conn, data_dir)
        conn.commit()
    with override_settings(DATA_DIR=data_dir):
        yield data_dir
