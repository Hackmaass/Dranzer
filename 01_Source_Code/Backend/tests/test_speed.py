"""The database is far away from the server, so every trip to it costs an officer time."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

from app.db import DatabaseRepository
from app.extensions import hooks, store
from app.services.event_bus import get_event_bus
from tests.test_known_gaps import submit


def test_officers_hear_about_a_case_before_the_extensions_work(client, citizen_headers, monkeypatch):
    order = []
    monkeypatch.setattr(hooks, "fire", lambda event, *more: order.append(event))
    monkeypatch.setattr(get_event_bus(), "publish_grievance_event", lambda kind, *more: order.append(kind))
    assert submit(client, citizen_headers, "Large pothole on the main road", "C001").status_code < 300
    assert order.index("grievance_created") < order.index("case_filed")


def test_only_one_statement_goes_without_a_group():
    """A connection saves every statement at once. Two that belong together need ``_connection(group=True)``."""
    app = Path(__file__).parents[1] / "app"
    wrong = []
    for path in (app / "db.py", app / "extensions" / "store.py"):
        for block in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if not isinstance(block, ast.With):
                continue
            calls = [
                item.context_expr for item in block.items
                if isinstance(item.context_expr, ast.Call) and getattr(item.context_expr.func, "attr", "") == "_connection"
            ]
            if not calls or calls[0].keywords:
                continue
            inner = block.body[0]
            if len(block.body) == 1 and isinstance(inner, ast.With) and ast.unparse(inner.items[0].context_expr) == "conn.transaction()":
                continue  # A group of its own.
            runs = {id(node) for node in ast.walk(block) if isinstance(node, ast.Call)
                    and getattr(node.func, "attr", "") in {"execute", "executemany"}}
            repeated = any(
                isinstance(loop, (ast.For, ast.While)) and any(id(node) in runs for node in ast.walk(loop))
                for loop in ast.walk(block)
            )
            if len(runs) != 1 or repeated:
                wrong.append(f"{path.name}:{block.lineno}")
    assert wrong == []


def test_one_question_is_one_trip(repo: DatabaseRepository):
    if repo._pool is None:
        pytest.skip("No throwaway PostgreSQL")
    with repo._connection() as conn:
        assert conn.autocommit


def test_a_group_is_saved_whole_or_not_at_all(repo: DatabaseRepository):
    if repo._pool is None:
        pytest.skip("No throwaway PostgreSQL")
    add = "INSERT INTO extension_records (kind, key, data) VALUES ('speed', 'a', '{}')"
    with pytest.raises(RuntimeError):
        with repo._connection(group=True) as conn:
            conn.execute(add)
            raise RuntimeError
    with repo._connection() as conn:
        assert conn.execute("SELECT COUNT(*) AS n FROM extension_records WHERE kind = 'speed'").fetchone()["n"] == 0


def _counted(repo: DatabaseRepository, monkeypatch) -> list[str]:
    import psycopg

    asked, real = [], psycopg.Connection.execute

    def execute(self, query, *more, **named):
        asked.append(str(query))
        return real(self, query, *more, **named)

    monkeypatch.setattr(psycopg.Connection, "execute", execute)
    return asked


def test_official_lists_are_asked_once(repo: DatabaseRepository, monkeypatch):
    if repo._pool is None:
        pytest.skip("No throwaway PostgreSQL")
    asked = _counted(repo, monkeypatch)
    for _ in range(3):
        assert repo.get_category("C001")["category_id"] == "C001"
        assert repo.get_category("nonsense") is None
        assert repo.get_department(repo.get_category("C003")["responsible_department_id"])
        assert len(repo.get_categories()) == 30
        assert store.get(repo, "policy_active", "now") is None
    assert len([query for query in asked if query]) == 3  # An empty one only asks whether the line is open.


def test_a_change_of_an_official_list_counts_at_once(repo: DatabaseRepository):
    first = {row["category_id"]: dict(row) for row in repo.get_categories()}
    departments = [dict(row) for row in repo.get_departments()]
    new = [{**row, "sla_days": row["sla_days"] + 1} for row in first.values()]
    try:
        with pytest.raises(RuntimeError):
            with repo.transaction():
                repo.replace_policy(departments, new)
                store.put(repo, "policy_active", "now", {"version": "V9"})
                assert repo.get_category("C001")["sla_days"] == first["C001"]["sla_days"] + 1  # Its own change.
                assert store.get(repo, "policy_active", "now")["data"]["version"] == "V9"
                raise RuntimeError
        assert repo.get_category("C001")["sla_days"] == first["C001"]["sla_days"]
        assert store.get(repo, "policy_active", "now") is None
        with repo.transaction():
            repo.replace_policy(departments, new)
            store.put(repo, "policy_active", "now", {"version": "V9"})
        assert repo.get_category("C001")["sla_days"] == first["C001"]["sla_days"] + 1
        assert store.get(repo, "policy_active", "now")["data"]["version"] == "V9"
    finally:
        repo.replace_policy(departments, list(first.values()))


def test_a_list_of_cases_is_one_question_without_search_numbers(repo: DatabaseRepository, monkeypatch, client, citizen_headers):
    if repo._pool is None:
        pytest.skip("No throwaway PostgreSQL")
    gid = submit(client, citizen_headers, "Large pothole on the main road", "C001").json()["grievance_id"]
    repo.list_grievances()
    asked = _counted(repo, monkeypatch)
    rows = [repo.get_grievance(gid), *repo.list_grievances()]
    assert len([query for query in asked if query]) == 2
    for row in rows:
        assert row["grievance_id"] == gid and "embedding" not in row
        assert row["before_media_version"] is None and row["after_media_version"] is None


def test_nobody_can_spoil_the_remembered_lists(repo: DatabaseRepository):
    if repo._pool is None:
        pytest.skip("No throwaway PostgreSQL")
    repo.get_category("C001")["sla_days"] = 999
    repo.get_departments()[0]["department_name"] = "x"
    assert repo.get_category("C001")["sla_days"] != 999
    assert repo.get_departments()[0]["department_name"] != "x"
