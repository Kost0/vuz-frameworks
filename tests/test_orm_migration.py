"""Тесты ПР9: перенос данных из базы ПР7 в модели Django."""

import sqlite3
from pathlib import Path

import pytest

from accounts.models import User
from catalog.models import Course, Theme
from db import import_sqlite_to_orm
from db.inspect_source_db import inspect_database
from homepage.sqlite_like import unicode_like
from progress.models import CompletedTheme, Progress

ROOT = Path(__file__).resolve().parent.parent
SOURCE_DB = ROOT / "data" / "tracker.sqlite"


def clear_target() -> None:
    CompletedTheme.objects.all().delete()
    Progress.objects.all().delete()
    Course.objects.all().delete()
    User.objects.all().delete()


def make_source(tmp_path: Path) -> Path:
    """Копия исходной базы: тесты не должны менять настоящий файл."""
    path = tmp_path / "source.sqlite"
    with sqlite3.connect(SOURCE_DB) as source, sqlite3.connect(path) as copy:
        source.backup(copy)
    return path


def test_inspect_reports_counts_without_changing_source(
    capsys: pytest.CaptureFixture[str],
):
    before = SOURCE_DB.read_bytes()
    counts = inspect_database(SOURCE_DB)
    assert counts == {
        "completed_themes": 6,
        "courses": 2,
        "progress": 3,
        "themes": 9,
        "users": 2,
    }
    out = capsys.readouterr().out
    assert "Таблица: themes" in out and "Количество записей: 9" in out
    assert SOURCE_DB.read_bytes() == before


def test_inspect_fails_for_missing_file(tmp_path: Path):
    with pytest.raises(FileNotFoundError):
        inspect_database(tmp_path / "none.sqlite")


def test_import_transfers_all_rows_with_keys_and_links(tmp_path: Path):
    clear_target()
    counts = import_sqlite_to_orm.import_data(make_source(tmp_path))
    assert counts == {
        "users": 2,
        "courses": 2,
        "themes": 9,
        "progress": 3,
        "completed_themes": 6,
    }
    assert User.objects.get(pk=2).name == "Анна"
    theme = Theme.objects.get(pk=7)
    assert (theme.course_id, theme.number) == (2, 2)
    progress = Progress.objects.get(pk=3)
    assert (progress.user_id, progress.course_id) == (2, 1)
    marked = CompletedTheme.objects.filter(progress_id=1)
    assert sorted(m.theme_id for m in marked) == [1, 2, 3]


def test_import_converts_dates_and_keeps_null(tmp_path: Path):
    source = make_source(tmp_path)
    with sqlite3.connect(source) as conn:
        conn.execute(
            "UPDATE completed_themes SET completed_at = '2026-10-17' "
            "WHERE progress_id = 1 AND theme_id = 1"
        )
    clear_target()
    import_sqlite_to_orm.import_data(source)
    dated = CompletedTheme.objects.get(progress_id=1, theme_id=1)
    assert dated.completed_at is not None
    assert dated.completed_at.isoformat() == "2026-10-17"
    assert CompletedTheme.objects.get(
        progress_id=1, theme_id=2).completed_at is None


def test_repeated_import_does_not_create_duplicates(tmp_path: Path):
    source = make_source(tmp_path)
    first = import_sqlite_to_orm.import_data(source)
    second = import_sqlite_to_orm.import_data(source)
    assert first == second
    assert Theme.objects.count() == 9


def test_import_updates_changed_rows_and_keeps_extra_rows(tmp_path: Path):
    User.objects.filter(pk=1).update(name="Другое имя")
    extra = User.objects.create(name="Новый", email="new@example.com")
    import_sqlite_to_orm.import_data(make_source(tmp_path))
    assert User.objects.get(pk=1).name == "Студент"
    assert User.objects.filter(pk=extra.pk).exists()


def test_import_refuses_source_with_broken_links(tmp_path: Path):
    source = make_source(tmp_path)
    with sqlite3.connect(source) as conn:
        conn.execute("PRAGMA foreign_keys = OFF")
        conn.execute(
            "INSERT INTO progress (id, user_id, course_id) VALUES (9, 99, 1)")
    clear_target()
    with pytest.raises(ValueError, match="нет студента 99"):
        import_sqlite_to_orm.import_data(source)
    assert User.objects.count() == 0


def test_import_fails_for_missing_source(tmp_path: Path):
    with pytest.raises(FileNotFoundError):
        import_sqlite_to_orm.import_data(tmp_path / "none.sqlite")


def test_shipped_fixture_matches_source_database(tmp_path: Path):
    """Данные fixtures/tracker.json совпадают с базой ПР7."""
    counts = import_sqlite_to_orm.target_counts()
    with sqlite3.connect(SOURCE_DB) as conn:
        expected = {
            table: conn.execute("SELECT COUNT(*) FROM " + table).fetchone()[0]
            for table in import_sqlite_to_orm.TABLES
        }
    assert counts == expected


# --- поиск без учёта регистра в SQLite ---


@pytest.mark.parametrize(
    ("pattern", "value", "expected"),
    [
        ("анна", "Анна", 1),
        ("%НН%", "Анна", 1),
        ("а_на", "Анна", 1),
        ("анн", "Анна", 0),
        ("100\\%", "100%", 1),
        ("100\\%", "1000", 0),
        ("python", "PYTHON", 1),
    ],
)
def test_unicode_like(pattern: str, value: str, expected: int):
    assert unicode_like(pattern, value, "\\") == expected


def test_unicode_like_null_values():
    assert unicode_like(None, "a") is None
    assert unicode_like("a", None) is None
