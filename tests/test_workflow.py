import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path
from threading import Barrier
from uuid import UUID

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import Engine, event, select
from sqlalchemy.exc import OperationalError, SQLAlchemyError

from wildburny import workflow
from wildburny.auth import current_user
from wildburny.domain import PurchaseRequest, RequestAction
from wildburny.schema import departments, history, requests, users
from wildburny.shared import Actor, append_event

REQUEST_ID = "11111111-1111-4111-8111-111111111111"
EMPLOYEE = Actor(1, "employee", "Employee", "employee", 1)
MANAGER = Actor(2, "manager", "Manager", "manager", 1)
BUYER = Actor(3, "buyer", "Buyer", "buyer", 2)
OTHER_MANAGER = Actor(4, "other", "Other manager", "manager", 2)


@pytest.fixture
def engine(db_engine: Engine) -> Engine:
    now = datetime.now(UTC)
    _, submitted = PurchaseRequest.submit(
        request_id=UUID(REQUEST_ID), author_id=EMPLOYEE.id, department_id=1, occurred_at=now
    )
    with db_engine.begin() as conn:
        conn.execute(departments.insert(), [{"id": 1, "name": "A"}, {"id": 2, "name": "B"}])
        for actor in (EMPLOYEE, MANAGER, BUYER, OTHER_MANAGER):
            conn.execute(
                users.insert().values(
                    id=actor.id,
                    username=actor.username,
                    display_name=actor.display_name,
                    password_hash="unused",
                    role=actor.role,
                    department_id=actor.department_id,
                )
            )
        conn.execute(
            requests.insert().values(
                id=REQUEST_ID,
                author_id=EMPLOYEE.id,
                department_id=1,
                title="Paper",
                description="A4",
                quantity=1,
                amount_kopecks=100,
                justification="Printing",
                status=submitted.to_status.value,
                version=1,
                created_at=now.isoformat(),
            )
        )
        append_event(conn, submitted)
    return db_engine


def snapshot(engine: Engine) -> tuple[dict, list[dict]]:
    engine.dispose()
    with engine.connect() as conn:
        row = conn.execute(select(requests)).mappings().one()
        events = conn.execute(select(history).order_by(history.c.id)).mappings()
        return dict(row), [dict(item) for item in events]


def approve(engine: Engine) -> None:
    workflow.apply_command(engine, MANAGER, REQUEST_ID, RequestAction.APPROVE)


def order(engine: Engine) -> None:
    workflow.apply_command(
        engine, BUYER, REQUEST_ID, RequestAction.PLACE_ORDER, order_number="WB-1"
    )


@pytest.mark.parametrize(
    ("actor", "action", "payload", "status", "number", "reason"),
    [
        (MANAGER, RequestAction.APPROVE, {}, "APPROVED", None, None),
        (MANAGER, RequestAction.REJECT, {"reason": "  Cost  "}, "REJECTED", None, "Cost"),
        (BUYER, RequestAction.PLACE_ORDER, {"order_number": " WB-2 "}, "ORDERED", "WB-2", None),
        (BUYER, RequestAction.COMPLETE, {}, "COMPLETED", "WB-1", None),
    ],
)
def test_committed_command_and_retry(engine, actor, action, payload, status, number, reason):
    if actor == BUYER:
        approve(engine)
    if action == RequestAction.COMPLETE:
        order(engine)
    before, previous_events = snapshot(engine)

    result = workflow.apply_command(engine, actor, REQUEST_ID, action, **payload)
    row, events = snapshot(engine)
    assert (
        result.model_dump(mode="json")
        == row
        == {
            **before,
            "status": status,
            "order_number": number,
            "version": before["version"] + 1,
        }
    )
    assert events[:-1] == previous_events
    last = events[-1]
    assert last["request_id"] == REQUEST_ID
    assert last["actor_id"] == actor.id
    assert last["action"] == action.value
    assert last["from_status"] == before["status"]
    assert last["to_status"] == status
    assert last["reason"] == reason
    assert last["order_number"] == number
    assert datetime.fromisoformat(last["occurred_at"]).utcoffset() is not None

    with pytest.raises(HTTPException) as error:
        workflow.apply_command(engine, actor, REQUEST_ID, action, **payload)
    assert error.value.status_code == 409
    assert snapshot(engine) == (row, events)


@pytest.mark.parametrize(
    ("actor", "action", "code"),
    [
        (OTHER_MANAGER, RequestAction.APPROVE, 404),
        (BUYER, RequestAction.PLACE_ORDER, 404),
        (EMPLOYEE, RequestAction.APPROVE, 403),
        (MANAGER, RequestAction.COMPLETE, 403),
        (MANAGER, RequestAction.REJECT, 422),
        (BUYER, RequestAction.COMPLETE, 409),
        (BUYER, RequestAction.APPROVE, 403),
    ],
)
def test_refusal_preserves_request_and_history(engine, actor, action, code):
    if action == RequestAction.COMPLETE or (actor == BUYER and action == RequestAction.APPROVE):
        approve(engine)
    before = snapshot(engine)
    with pytest.raises(HTTPException) as error:
        workflow.apply_command(engine, actor, REQUEST_ID, action, reason="  ")
    assert error.value.status_code == code
    assert snapshot(engine) == before


@pytest.mark.parametrize("after_insert", [False, True])
def test_failure_between_update_and_commit_rolls_back_both_writes(
    engine, monkeypatch, after_insert
):
    approve(engine)
    before = snapshot(engine)

    def fail(conn, transition):
        assert conn.scalar(select(requests.c.order_number)) == "WB-1"
        if after_insert:
            append_event(conn, transition)
        raise SQLAlchemyError("write failed")

    monkeypatch.setattr(workflow, "append_event", fail)
    with pytest.raises(SQLAlchemyError, match="write failed"):
        order(engine)
    assert snapshot(engine) == before


def test_process_exit_after_update_leaves_no_partial_order(engine):
    approve(engine)
    before, previous_events = snapshot(engine)
    child = """
import os

from sqlalchemy import select
from wildburny.database import create_database_engine
from test_workflow import order, requests, workflow

def stop_before_history(conn, transition):
    state = select(requests.c.status, requests.c.order_number, requests.c.version)
    print(*conn.execute(state).one(), flush=True)
    os._exit(73)

workflow.append_event = stop_before_history
order(create_database_engine())
"""
    tests = Path(__file__).resolve().parent
    result = subprocess.run(
        [sys.executable, "-B", "-c", child],
        cwd=tests,
        env={
            **os.environ,
            "PYTHONPATH": str(tests.parent / "src"),
            "WILDBURNY_DATABASE_URL": engine.url.render_as_string(hide_password=False),
        },
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert result.returncode == 73, result.stderr
    assert result.stdout.strip() == f"ORDERED WB-1 {before['version'] + 1}"
    assert snapshot(engine) == (before, previous_events)

    order(engine)
    row, events = snapshot(engine)
    assert row["status"] == "ORDERED"
    assert row["order_number"] == "WB-1"
    assert row["version"] == before["version"] + 1
    assert events[:-1] == previous_events
    assert events[-1]["action"] == RequestAction.PLACE_ORDER


@pytest.mark.parametrize("ordering", [False, True], ids=["approve-vs-reject", "two-orders"])
def test_only_one_command_can_commit_the_same_version(engine, ordering):
    if ordering:
        approve(engine)
        commands = [
            (BUYER, RequestAction.PLACE_ORDER, {"order_number": "A"}),
            (BUYER, RequestAction.PLACE_ORDER, {"order_number": "B"}),
        ]
    else:
        commands = [
            (MANAGER, RequestAction.APPROVE, {}),
            (MANAGER, RequestAction.REJECT, {"reason": "Cost"}),
        ]
    before, previous_events = snapshot(engine)
    barrier = Barrier(2, timeout=5)
    connections = []

    @event.listens_for(engine, "before_cursor_execute")
    def synchronize(conn, cursor, statement, parameters, context, executemany):
        if context.isupdate:
            connections.append(conn.connection.driver_connection)
            barrier.wait()

    def attempt(command):
        actor, action, payload = command
        try:
            return workflow.apply_command(engine, actor, REQUEST_ID, action, **payload)
        except HTTPException as error:
            assert error.status_code == 409
            return None

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(attempt, commands))
    assert len(connections) == 2 and connections[0] is not connections[1]
    assert results.count(None) == 1
    winner = 1 - results.index(None)
    actor, action, payload = commands[winner]
    row, events = snapshot(engine)
    assert row == results[winner].model_dump(mode="json")
    assert row["version"] == before["version"] + 1
    assert row["order_number"] == payload.get("order_number")
    assert events[:-1] == previous_events
    assert events[-1]["action"] == action.value
    assert events[-1]["actor_id"] == actor.id
    assert events[-1]["to_status"] == row["status"]
    assert events[-1]["reason"] == payload.get("reason")
    assert events[-1]["order_number"] == row["order_number"]


def test_database_lock_without_changed_version_is_not_a_conflict(engine):
    before = snapshot(engine)

    @event.listens_for(engine, "begin")
    def limit_wait(conn):
        conn.exec_driver_sql("SET LOCAL lock_timeout = '100ms'")

    with engine.begin() as writer:
        writer.execute(select(requests.c.id).with_for_update())
        with pytest.raises(OperationalError) as error:
            approve(engine)
        assert error.value.orig.sqlstate == "55P03"
    assert snapshot(engine) == before


@pytest.fixture
def client(engine):
    app = FastAPI()
    app.include_router(workflow.router)
    app.state.db_engine = engine
    app.state.actor = MANAGER
    app.dependency_overrides[current_user] = lambda: app.state.actor
    with TestClient(app) as session:
        yield session


@pytest.mark.parametrize(
    ("command", "actor", "payload"),
    [
        ("approve", MANAGER, {}),
        ("reject", MANAGER, {"reason": "Повтор"}),
        ("order", BUYER, {"order_number": "WB-10"}),
        ("complete", BUYER, {}),
    ],
)
def test_only_command_fields_are_accepted(client, engine, command, actor, payload):
    if actor == BUYER:
        approve(engine)
    if command == "complete":
        order(engine)
    client.app.state.actor = actor
    original = snapshot(engine)
    route = f"/api/requests/{REQUEST_ID}/{command}"
    assert client.post(f"/api/requests/bad%00id/{command}", json=payload).status_code == 422
    for field in (
        "author_id",
        "department_id",
        "actor_id",
        "version",
        "title",
        "amount_kopecks",
        "status",
    ):
        response = client.post(route, json={**payload, field: 2})
        assert response.status_code == 422
    assert (
        client.post(route, content="null", headers={"Content-Type": "application/json"}).status_code
        == 422
    )
    if payload:
        field = next(iter(payload))
        for bad in (None, False, 2, "a\x00b", "  ", "", "x" * 1001):
            assert client.post(route, json={field: bad}).status_code == 422
        assert client.post(route).status_code == 422
    assert snapshot(engine) == original
    response = client.post(route, json=payload)
    assert response.status_code == 200
    assert response.json() == snapshot(engine)[0]
    assert client.post(route, json=payload).status_code == 409


def test_decision_with_no_body_requires_manager_of_the_right_department(client, engine):
    route = f"/api/requests/{REQUEST_ID}/approve"
    original = snapshot(engine)
    for actor, expected in ((EMPLOYEE, 403), (OTHER_MANAGER, 404), (BUYER, 404)):
        client.app.state.actor = actor
        assert client.post(route).status_code == expected
        assert snapshot(engine) == original
    client.app.state.actor = MANAGER
    assert client.post(route).status_code == 200
    client.app.state.actor = BUYER
    assert (
        client.post(f"/api/requests/{REQUEST_ID}/order", json={"order_number": "WB-42"}).status_code
        == 200
    )
    assert client.post(f"/api/requests/{REQUEST_ID}/complete").status_code == 200
    row, events = snapshot(engine)
    assert row["status"] == "COMPLETED"
    assert row["version"] == len(events) == 4
