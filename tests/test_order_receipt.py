import pytest
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from test_purchase_flow import CONTENTS, URL

from wildburny import workflow
from wildburny.schema import requests

pytest_plugins = ("test_purchase_flow",)


@pytest.mark.parametrize(
    ("rollback", "intervening_order", "retry_code", "saved_number"),
    [
        pytest.param(True, False, 200, "WB-A", id="rollback"),
        pytest.param(False, False, 409, "WB-A", id="committed"),
        pytest.param(True, True, 409, "WB-B", id="another-order"),
    ],
)
def test_retry_without_first_receipt(
    accounts, monkeypatch, rollback, intervening_order, retry_code, saved_number
):
    client, headers = accounts
    created = client.post(URL, headers=headers["employee1"], json=CONTENTS)
    assert created.status_code == 201
    path = f"{URL}/{created.json()['id']}"
    assert client.post(path + "/approve", headers=headers["manager1"]).status_code == 200
    buyer = headers["buyer1"]

    def order(number):
        return client.post(path + "/order", headers=buyer, json={"order_number": number})

    def interrupt(conn, event):
        assert conn.scalar(select(requests.c.order_number)) == event.order_number == "WB-A"
        raise SQLAlchemyError("Interrupted before recording the order")

    def snapshot():
        client.app.state.db_engine.dispose()
        item = client.get(path, headers=buyer)
        history = client.get(path + "/history", headers=buyer)
        assert item.status_code == history.status_code == 200
        return item.json(), history.json()

    approved, previous = snapshot()
    assert (approved["status"], approved["version"], approved["order_number"]) == (
        "APPROVED",
        2,
        None,
    )
    assert [row["action"] for row in previous] == ["SUBMIT", "APPROVE"]
    with monkeypatch.context() as patch:
        if rollback:
            patch.setattr(workflow, "append_event", interrupt)
        first_status = order("WB-A").status_code
    if intervening_order:
        assert order("WB-B").status_code == 200

    before_retry = snapshot()
    retry = order("WB-A")
    item, events = snapshot()
    assert first_status == (503 if rollback else 200)
    assert retry.status_code == retry_code
    if retry_code == 409:
        assert before_retry == (item, events)
    else:
        assert before_retry == (approved, previous)
    assert item["status"] == "ORDERED"
    assert item["version"] == len(events) == 3
    assert events[:-1] == previous
    assert events[-1]["action"] == "PLACE_ORDER"
    assert events[-1]["order_number"] == item["order_number"] == saved_number
    print(
        f"discarded={first_status} intervening={intervening_order} retry={retry.status_code} "
        f"order={item['order_number']} version={item['version']} events={len(events)}"
    )
