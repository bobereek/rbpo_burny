from secrets import token_hex

import pytest
from fastapi.testclient import TestClient
from playwright.sync_api import Route, expect, sync_playwright

from wildburny.main import create_app
from wildburny.seed import seed

ORIGIN = "http://wildburny.test"


@pytest.fixture(params=[375, 1366], ids=["mobile", "desktop"])
def workspace(tmp_path, request):
    app = create_app(database_path=tmp_path / "browser.sqlite3", jwt_secret=token_hex(32))
    passwords = {role: token_hex(24) for role in ("employee", "manager", "buyer")}
    with TestClient(app) as client, sync_playwright() as runtime:
        seed(app.state.db_engine, passwords)

        def serve(route: Route):
            request = route.request
            assert request.url.startswith(ORIGIN + "/")
            response = client.request(
                request.method,
                request.url.removeprefix(ORIGIN),
                headers=request.headers,
                content=request.post_data_buffer,
            )
            route.fulfill(
                status=response.status_code, headers=dict(response.headers), body=response.content
            )

        browser = runtime.chromium.launch()
        try:
            page = browser.new_page(
                viewport={"width": request.param, "height": 780}, locale="ru-RU"
            )
            page.route("**/*", serve)
            page.goto(ORIGIN)
            yield page, passwords
        finally:
            browser.close()


def test_purchase_and_rejection_across_three_accounts(workspace):
    page, passwords = workspace
    details = page.locator(".req-details")
    history = page.locator(".req-history li")
    rows = page.locator(".req-row")

    def click(name):
        page.get_by_role("button", name=name, exact=True).click()

    def login(role):
        page.get_by_label("Логин").fill(role)
        page.get_by_label("Пароль", exact=True).fill(passwords[role])
        click("Войти")
        expect(page.locator(".req-count")).not_to_have_text("")
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        assert page.evaluate("localStorage.length + sessionStorage.length") == 0
        assert not page.context.cookies()

    def logout():
        click("Закрыть")
        click("Выйти")
        expect(page.get_by_label("Логин")).to_be_visible()
        expect(rows).to_have_count(0)
        expect(details).to_have_count(0)

    def create(title):
        click("Новая заявка")
        page.get_by_label("Название", exact=True).fill(title)
        page.get_by_label("Описание").fill("Оборудование для переговорной")
        page.get_by_label("Количество, шт.").fill("1")
        page.get_by_label("Общая сумма, ₽").fill("1290,05")
        page.get_by_label("Обоснование").fill("Для презентаций")
        click("Отправить на согласование")
        expect(rows.filter(has_text=title)).to_have_count(1)

    def open_card(title, status):
        rows.filter(has_text=title).click()
        expect(details.locator(".req-status")).to_have_text(status)
        assert page.locator("dialog").evaluate("el => el.scrollWidth <= el.clientWidth")

    login("employee")
    create("Экран")
    create("Кабель")
    open_card("Кабель", "На согласовании")
    expect(history).to_have_count(1)
    logout()

    login("manager")
    open_card("Кабель", "На согласовании")
    click("Отклонить")
    page.get_by_label("Причина отклонения").fill("Есть на складе")
    click("Подтвердить отклонение")
    expect(history).to_have_count(2)
    click("Закрыть")
    open_card("Экран", "На согласовании")
    click("Одобрить")
    expect(history).to_have_count(2)
    logout()

    login("buyer")
    expect(rows).to_have_count(1)
    open_card("Экран", "Одобрена")
    page.get_by_label("Номер заказа").fill("Б-203")
    click("Оформить заказ")
    expect(history).to_have_count(3)
    click("Завершить закупку")
    expect(history).to_have_count(4)
    logout()

    login("employee")
    open_card("Экран", "Завершена")
    expect(details).to_contain_text("Б-203")
    expect(history).to_have_count(4)
    click("Закрыть")
    open_card("Кабель", "Отклонена")
    expect(history.last).to_contain_text("Есть на складе")
    logout()
