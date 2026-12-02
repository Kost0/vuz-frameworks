"""Тесты ПР7: схема SQLite, импорт из JSON и SQL-запросы.

После перехода на ORM (ПР9) SQL-слой остаётся в проекте как предыдущая
реализация. Его тесты работают с отдельной временной базой, созданной из
sql/schema.sql и JSON-файлов, и не зависят от базы Django.
"""

import json
import re
import shutil
import sqlite3
from collections.abc import Iterator
from pathlib import Path

import pytest

from db import database
from db.database import connect, create_schema, get_connection
from db.import_json import (
    SourceData,
    clear_data,
    count_rows,
    import_all,
    main,
    read_source_data,
    verify_import,
)
from db.queries import (
    QUERIES,
    QUERIES_PATH,
    fetch_all,
    fetch_one,
    load_queries,
    mark_theme_completed,
)

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(autouse=True)
def temp_data_dir(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[Path]:
    """Копия JSON и свежая временная база SQLite (как в ПР7)."""
    data_dir = tmp_path / "data"
    shutil.copytree(
        ROOT / "data",
        data_dir,
        ignore=shutil.ignore_patterns("*.sqlite"),
    )
    monkeypatch.setattr(database, "DB_PATH", data_dir / "tracker.sqlite")
    with connect() as conn:
        create_schema(conn)
        import_all(conn, data_dir)
        conn.commit()
    yield data_dir


TABLES = {
    "users",
    "courses",
    "themes",
    "progress",
    "completed_themes",
}

# Значения параметров для проверки каждого запроса, где есть знак ?.
SAMPLE_PARAMS: dict[str, tuple] = {
    "courses_latest": (3,),
    "user_by_id": (1,),
    "course_by_id": (1,),
    "theme_in_course": (1, 2),
    "progress_for_user_course": (1, 1),
    "theme_completed_by": (1,),
    "theme_statuses": (1, 1),
    "progress_by_id": (1,),
    "student_progress": (1,),
    "courses_not_started": (1, 0),
    "popular_courses": (2,),
    "progress_ensure": (1, 2),
    "theme_mark_completed": (1, 4, "2026-10-17"),
}


def table_names(conn: sqlite3.Connection) -> set[str]:
    rows = conn.execute(
        "SELECT name FROM sqlite_master WHERE type = 'table'"
    ).fetchall()
    return {row["name"] for row in rows}


def empty_database(tmp_path: Path) -> sqlite3.Connection:
    """Новая база только со структурой, без данных."""
    conn = get_connection(tmp_path / "empty.sqlite")
    create_schema(conn)
    return conn


# --- структура базы данных ---


def test_schema_creates_all_tables(tmp_path: Path):
    conn = empty_database(tmp_path)
    assert TABLES <= table_names(conn)
    conn.close()


def test_schema_can_be_executed_twice(tmp_path: Path):
    conn = empty_database(tmp_path)
    create_schema(conn)
    assert TABLES <= table_names(conn)
    conn.close()


def test_primary_and_foreign_keys_are_defined(tmp_path: Path):
    conn = empty_database(tmp_path)
    for table in TABLES:
        columns = conn.execute(f"PRAGMA table_info({table})").fetchall()
        assert any(column["pk"] for column in columns), table
    foreign_keys = {
        table: {
            (row["from"], row["table"])
            for row in conn.execute(f"PRAGMA foreign_key_list({table})")
        }
        for table in ("themes", "progress", "completed_themes")
    }
    assert foreign_keys["themes"] == {("course_id", "courses")}
    assert foreign_keys["progress"] == {
        ("user_id", "users"),
        ("course_id", "courses"),
    }
    assert foreign_keys["completed_themes"] == {
        ("progress_id", "progress"),
        ("theme_id", "themes"),
    }
    conn.close()


def test_nullable_field_is_only_completed_at(tmp_path: Path):
    conn = empty_database(tmp_path)
    nullable = {
        (table, column["name"])
        for table in TABLES
        for column in conn.execute(f"PRAGMA table_info({table})")
        if not column["notnull"] and not column["pk"]
    }
    assert nullable == {("completed_themes", "completed_at")}
    conn.close()


def test_connection_enables_foreign_keys_and_row_factory(tmp_path: Path):
    conn = get_connection(tmp_path / "x.sqlite")
    assert conn.execute("PRAGMA foreign_keys").fetchone()[0] == 1
    assert conn.row_factory is sqlite3.Row
    conn.close()


def test_foreign_key_violation_is_rejected():
    with connect() as conn:
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                "INSERT INTO progress (user_id, course_id) VALUES (?, ?)",
                (999, 1),
            )


def test_not_null_and_unique_constraints():
    with connect() as conn:
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute("INSERT INTO courses (id, name) VALUES (9, NULL)")
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                "INSERT INTO progress (user_id, course_id) VALUES (1, 1)"
            )


def test_connect_closes_connection(tmp_path: Path):
    with connect(tmp_path / "c.sqlite") as conn:
        conn.execute("SELECT 1")
    with pytest.raises(sqlite3.ProgrammingError):
        conn.execute("SELECT 1")


# --- перенос данных из JSON ---


def test_import_counts_match_json(temp_data_dir: Path):
    source = read_source_data(temp_data_dir)
    with connect() as conn:
        assert count_rows(conn) == source.expected_counts()
    assert source.expected_counts() == {
        "users": 2,
        "courses": 2,
        "themes": 9,
        "progress": 3,
        "completed_themes": 6,
    }


def test_import_transforms_nested_json_into_rows():
    with connect() as conn:
        themes = fetch_all(conn, "theme_statuses", (1, 1))
        assert [row["number"] for row in themes] == [1, 2, 3, 4, 5]
        assert [row["completed"] for row in themes] == [1, 1, 1, 0, 0]
        marks = conn.execute(
            "SELECT progress_id, theme_id FROM completed_themes "
            "ORDER BY progress_id, theme_id"
        ).fetchall()
        assert len(marks) == 6
        dates = conn.execute(
            "SELECT completed_at FROM completed_themes"
        ).fetchall()
        assert all(row["completed_at"] is None for row in dates)


def test_shipped_database_matches_json():
    """Файл data/tracker.sqlite из проекта соответствует JSON-файлам."""
    path = ROOT / "data" / "tracker.sqlite"
    assert path.exists(), "создайте базу: python -m db.import_json"
    source = read_source_data(ROOT / "data")
    with connect(path) as conn:
        assert count_rows(conn) == source.expected_counts()


def test_repeated_import_is_refused_without_reset(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setattr(database, "DB_PATH", tmp_path / "new.sqlite")
    assert main([]) == 0
    assert main([]) == 1
    with connect() as conn:
        assert sum(count_rows(conn).values()) == 22
    assert main(["--reset"]) == 0
    with connect() as conn:
        assert sum(count_rows(conn).values()) == 22


def test_reset_replaces_changes_made_in_database(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setattr(database, "DB_PATH", tmp_path / "new.sqlite")
    assert main([]) == 0
    with connect() as conn:
        mark_theme_completed(conn, 1, 2, 6, "2026-10-17")
        assert count_rows(conn)["completed_themes"] == 7
    assert main(["--reset"]) == 0
    with connect() as conn:
        assert count_rows(conn)["completed_themes"] == 6


def write_source(tmp_path: Path, progress: list[dict]) -> Path:
    data_dir = tmp_path / "src"
    data_dir.mkdir()
    for name in ("users.json", "courses.json"):
        (data_dir / name).write_bytes((ROOT / "data" / name).read_bytes())
    (data_dir / "progress.json").write_text(
        json.dumps(progress), encoding="utf-8"
    )
    return data_dir


def test_import_rejects_marks_for_missing_themes(tmp_path: Path):
    data_dir = write_source(
        tmp_path,
        [
            {
                "id": 1,
                "user_id": 1,
                "course_id": 1,
                "completed_theme_ids": [1, 77],
            }
        ],
    )
    conn = empty_database(tmp_path)
    with pytest.raises(ValueError, match="несуществующих темах"):
        import_all(conn, data_dir)
    conn.rollback()
    assert sum(count_rows(conn).values()) == 0
    conn.close()


def test_import_order_matters_for_foreign_keys(tmp_path: Path):
    data_dir = write_source(
        tmp_path,
        [{"id": 1, "user_id": 99, "course_id": 1, "completed_theme_ids": []}],
    )
    conn = empty_database(tmp_path)
    with pytest.raises(sqlite3.IntegrityError):
        import_all(conn, data_dir)
    conn.close()


def test_verify_import_finds_incomplete_import(temp_data_dir: Path):
    source = read_source_data(temp_data_dir)
    with connect() as conn:
        conn.execute("DELETE FROM completed_themes WHERE theme_id = 1")
        with pytest.raises(ValueError, match="completed_themes"):
            verify_import(conn, source)


def test_clear_data_empties_all_tables():
    with connect() as conn:
        clear_data(conn)
        assert sum(count_rows(conn).values()) == 0
        assert TABLES <= table_names(conn)


def test_source_data_counts_without_files():
    source = SourceData(
        users=[{"id": 1}],
        courses={"1": {"themes": [{}, {}]}},
        progress=[{"completed_theme_ids": [1]}],
    )
    assert source.expected_counts()["themes"] == 2


# --- файл запросов sql/queries.sql ---


def test_queries_file_has_at_least_ten_queries():
    assert QUERIES_PATH.exists()
    assert len(QUERIES) >= 10
    assert QUERIES == load_queries()


def test_every_query_is_a_single_statement_and_runs():
    with connect() as conn:
        for name in QUERIES:
            params = SAMPLE_PARAMS.get(name, ())
            placeholders = QUERIES[name].count("?")
            assert placeholders == len(params), name
            conn.execute(QUERIES[name], params).fetchall()
        conn.rollback()


def test_queries_cover_all_required_kinds():
    def count(pattern: str) -> int:
        return sum(
            re.search(pattern, sql, re.IGNORECASE | re.DOTALL)
            is not None
            for sql in QUERIES.values()
        )

    assert count(r"^SELECT\b(?!.*\bJOIN\b)(?!.*\bWHERE\b)") >= 2
    assert count(r"\bWHERE\b") >= 2
    assert count(r"\bJOIN\b") >= 2
    assert count(r"\bCOUNT\(") >= 2
    assert count(r"\bGROUP BY\b") >= 2
    assert count(r"\bHAVING\b") >= 1
    assert count(r"\b(MIN|MAX|AVG|SUM)\(") >= 1


def test_queries_use_parameters_not_string_building():
    sources = [
        *(ROOT / "db").glob("*.py"),
        *(ROOT / "accounts").glob("*.py"),
        *(ROOT / "catalog").glob("*.py"),
        *(ROOT / "progress").glob("*.py"),
        *(ROOT / "homepage").glob("*.py"),
    ]
    for path in sources:
        text = path.read_text(encoding="utf-8")
        assert not re.search(r"execute(many)?\(\s*f[\"']", text), path
        assert not re.search(r"execute(many)?\([^)]*[\"']\s*%", text), path


def test_parameter_value_cannot_change_the_query():
    with connect() as conn:
        for evil in ("1 OR 1=1", "1; DROP TABLE users", "' OR '1'='1"):
            assert fetch_all(conn, "course_by_id", (evil,)) == []
        assert "users" in table_names(conn)
        assert len(fetch_all(conn, "students_list")) == 2


def test_rows_are_accessible_by_name():
    with connect() as conn:
        row = fetch_one(conn, "course_by_id", (1,))
    assert row is not None
    assert row["name"] == "Разработка на Python"
    assert row.keys() == ["id", "name"]


# --- результаты запросов ---


def test_list_query_returns_sorted_students():
    with connect() as conn:
        names = [row["name"] for row in fetch_all(conn, "students_list")]
    assert names == ["Анна", "Студент"]


def test_where_query_filters_records():
    with connect() as conn:
        assert fetch_one(conn, "course_by_id", (2,)) is not None
        assert fetch_one(conn, "course_by_id", (999,)) is None
        theme = fetch_one(conn, "theme_in_course", (2, 4))
        assert theme is not None and theme["name"] == "Профилирование"
        assert fetch_one(conn, "theme_in_course", (2, 5)) is None


def test_limit_query_returns_requested_number():
    with connect() as conn:
        assert len(fetch_all(conn, "courses_latest", (1,))) == 1
        assert len(fetch_all(conn, "courses_latest", (10,))) == 2


def test_join_query_returns_data_of_three_tables():
    with connect() as conn:
        rows = fetch_all(conn, "progress_list")
    assert [
        (r["user_name"], r["course_name"], r["completed_count"], r["percent"])
        for r in rows
    ] == [
        ("Студент", "Разработка на Python", 3, 60),
        ("Анна", "Разработка на Go", 2, 50),
        ("Анна", "Разработка на Python", 1, 20),
    ]


def test_left_join_keeps_themes_that_are_not_completed():
    with connect() as conn:
        rows = fetch_all(conn, "theme_statuses", (None, 1))
    assert len(rows) == 5
    assert {row["completed"] for row in rows} == {0}


def test_progress_percent_is_zero_for_course_without_themes():
    with connect() as conn:
        conn.execute("INSERT INTO courses (id, name) VALUES (3, 'Пустой')")
        conn.execute("INSERT INTO progress (user_id, course_id) VALUES (1, 3)")
        row = fetch_one(conn, "student_progress", (1,))
        rows = fetch_all(conn, "student_progress", (1,))
    assert row is not None
    assert [r["percent"] for r in rows] == [60, 0]
    assert rows[1]["themes_count"] == 0


def test_count_query_and_empty_result_of_aggregate():
    with connect() as conn:
        totals = fetch_one(conn, "totals_counts")
        assert totals is not None
        assert totals["themes_count"] == 9
        clear_data(conn)
        empty = fetch_one(conn, "totals_counts")
        assert empty is not None
        assert empty["themes_count"] == 0
        stats = fetch_one(conn, "themes_stats")
        assert stats is not None
        assert stats["avg_themes"] is None


def test_count_column_ignores_null_values():
    with connect() as conn:
        before = fetch_one(conn, "marks_summary")
        assert before is not None
        assert (before["marks_total"], before["marks_dated"]) == (6, 0)
        mark_theme_completed(conn, 1, 1, 4, "2026-10-17")
        after = fetch_one(conn, "marks_summary")
    assert after is not None
    assert (after["marks_total"], after["marks_dated"]) == (7, 1)
    assert after["marks_undated"] == 6


def test_min_max_avg_sum_over_courses():
    with connect() as conn:
        stats = fetch_one(conn, "themes_stats")
    assert stats is not None
    assert tuple(stats) == (4, 5, 4.5, 9)


def test_group_by_counts_per_group():
    with connect() as conn:
        courses = fetch_all(conn, "course_students_stats")
        students = fetch_all(conn, "student_activity_stats")
    assert [(r["course_name"], r["students_count"]) for r in courses] == [
        ("Разработка на Python", 2),
        ("Разработка на Go", 1),
    ]
    assert [(r["user_name"], r["courses_count"]) for r in students] == [
        ("Анна", 2),
        ("Студент", 1),
    ]


def test_group_by_keeps_course_without_students():
    with connect() as conn:
        conn.execute("INSERT INTO courses (id, name) VALUES (3, 'Новый')")
        rows = fetch_all(conn, "course_students_stats")
    assert rows[-1]["course_name"] == "Новый"
    assert rows[-1]["students_count"] == 0


def test_having_filters_groups_and_threshold_changes_result():
    with connect() as conn:
        assert [
            r["course_name"] for r in fetch_all(conn, "popular_courses", (1,))
        ] == ["Разработка на Python", "Разработка на Go"]
        assert [
            r["course_name"] for r in fetch_all(conn, "popular_courses", (2,))
        ] == ["Разработка на Python"]
        assert fetch_all(conn, "popular_courses", (3,)) == []


def test_not_in_subquery_excludes_started_courses():
    with connect() as conn:
        student = fetch_all(conn, "courses_not_started", (1, 0))
        anna = fetch_all(conn, "courses_not_started", (2, 0))
        strict = fetch_all(conn, "courses_not_started", (1, 5))
    assert [r["name"] for r in student] == ["Разработка на Go"]
    assert anna == []
    assert strict == []


def test_mark_theme_completed_creates_progress_once():
    with connect() as conn:
        first = mark_theme_completed(conn, 1, 2, 6, "2026-10-17")
        second = mark_theme_completed(conn, 1, 2, 6, "2026-10-18")
        assert first == second == 4
        rows = conn.execute(
            "SELECT completed_at FROM completed_themes WHERE progress_id = 4"
        ).fetchall()
    assert [row["completed_at"] for row in rows] == ["2026-10-17"]
