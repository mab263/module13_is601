import uuid

import pytest
from playwright.sync_api import expect
from sqlalchemy import text

pytestmark = pytest.mark.e2e

PASSWORD = "secret123"


def unique_email():
    return f"e2e-{uuid.uuid4().hex[:10]}@example.com"


def stored_users(database_engine):
    """Read the users straight from the database, bypassing the app."""
    with database_engine.connect() as connection:
        return connection.execute(
            text("SELECT email, password_hash FROM users ORDER BY id")
        ).all()


def token_in_storage(page):
    return page.evaluate("() => localStorage.getItem('access_token')")


def record_posts(page):
    """Collect the URL of every POST the page sends."""
    posts = []
    page.on(
        "request",
        lambda request: posts.append(request.url) if request.method == "POST" else None,
    )
    return posts


def create_user_through_the_api(page, live_server, email, password=PASSWORD):
    response = page.request.post(
        f"{live_server}/register", data={"email": email, "password": password}
    )
    assert response.status == 201


def fill_register(page, email, password, confirm=None):
    page.goto("/register")
    page.fill("#email", email)
    page.fill("#password", password)
    page.fill("#confirm-password", password if confirm is None else confirm)


def fill_login(page, email, password):
    page.goto("/login")
    page.fill("#email", email)
    page.fill("#password", password)


def submit_register(page, email, password, confirm=None):
    fill_register(page, email, password, confirm)
    page.click("#register-form button[type=submit]")


def submit_login(page, email, password):
    fill_login(page, email, password)
    page.click("#login-form button[type=submit]")


# ---- positive tests --------------------------------------------------------


def test_register_with_valid_data(auth_page, database_engine):
    email = unique_email()
    submit_register(auth_page, email, PASSWORD)

    expect(auth_page.locator("#success-message")).to_have_text("Registration successful!")
    expect(auth_page.locator("#welcome-message")).to_have_text(f"Signed in as {email}.")
    expect(auth_page.locator("#error-message")).to_have_text("")
    token = token_in_storage(auth_page)
    assert token is not None and len(token.split(".")) == 3
    ((stored_email, password_hash),) = stored_users(database_engine)
    assert stored_email == email
    assert password_hash.startswith("$2") and PASSWORD not in password_hash


def test_login_with_correct_credentials(auth_page, live_server):
    email = unique_email()
    create_user_through_the_api(auth_page, live_server, email)
    auth_page.goto("/login")
    assert token_in_storage(auth_page) is None

    submit_login(auth_page, email, PASSWORD)

    expect(auth_page.locator("#success-message")).to_have_text("Login successful!")
    expect(auth_page.locator("#welcome-message")).to_have_text(f"Signed in as {email}.")
    expect(auth_page.locator("#logout-button")).to_be_visible()
    token = token_in_storage(auth_page)
    assert token is not None and len(token.split(".")) == 3


def test_the_token_is_remembered_on_other_pages(auth_page):
    submit_register(auth_page, unique_email(), PASSWORD)
    expect(auth_page.locator("#success-message")).to_have_text("Registration successful!")

    auth_page.goto("/login")
    expect(auth_page.locator("#logout-button")).to_be_visible()
    auth_page.reload()
    expect(auth_page.locator("#logout-button")).to_be_visible()


def test_logging_out_removes_the_token(auth_page):
    submit_register(auth_page, unique_email(), PASSWORD)
    expect(auth_page.locator("#logout-button")).to_be_visible()

    auth_page.click("#logout-button")

    expect(auth_page.locator("#success-message")).to_have_text("You have been logged out.")
    expect(auth_page.locator("#logout-button")).to_be_hidden()
    assert token_in_storage(auth_page) is None


def test_register_then_log_out_then_log_in(auth_page):
    email = unique_email()
    submit_register(auth_page, email, PASSWORD)
    expect(auth_page.locator("#success-message")).to_have_text("Registration successful!")
    auth_page.click("#logout-button")
    assert token_in_storage(auth_page) is None

    submit_login(auth_page, email, PASSWORD)

    expect(auth_page.locator("#success-message")).to_have_text("Login successful!")
    assert token_in_storage(auth_page) is not None


# ---- negative tests: registration ------------------------------------------

REGISTER_PROBLEMS = [
    ("not-an-email", PASSWORD, None, "email-error", "Enter a valid email address."),
    ("alice@", PASSWORD, None, "email-error", "Enter a valid email address."),
    ("", PASSWORD, None, "email-error", "Enter a valid email address."),
    ("ok@example.com", "short", None, "password-error", "Password must be at least 8 characters."),
    ("ok@example.com", "1234567", None, "password-error", "Password must be at least 8 characters."),
    ("ok@example.com", "a" * 73, None, "password-error", "Password must be at most 72 bytes."),
    ("ok@example.com", PASSWORD, "different1", "confirm-password-error", "Passwords do not match."),
]


@pytest.mark.parametrize("email, password, confirm, error_id, message", REGISTER_PROBLEMS)
def test_register_shows_client_side_errors(
    auth_page, database_engine, email, password, confirm, error_id, message
):
    posts = record_posts(auth_page)
    submit_register(auth_page, email, password, confirm)

    expect(auth_page.locator(f"#{error_id}")).to_have_text(message)
    expect(auth_page.locator("#success-message")).to_have_text("")
    assert posts == []  # the browser stopped it before sending anything
    assert token_in_storage(auth_page) is None
    assert stored_users(database_engine) == []


@pytest.mark.parametrize("password", ["short", "1234567", "a" * 73])
def test_the_server_also_rejects_bad_passwords(auth_page, live_server, database_engine, password):
    response = auth_page.request.post(
        f"{live_server}/register", data={"email": unique_email(), "password": password}
    )
    assert response.status in (400, 422)
    assert stored_users(database_engine) == []


def test_registering_an_existing_email_shows_the_server_error(
    auth_page, live_server, database_engine
):
    email = unique_email()
    create_user_through_the_api(auth_page, live_server, email)

    submit_register(auth_page, email, PASSWORD)

    expect(auth_page.locator("#error-message")).to_contain_text("already registered")
    expect(auth_page.locator("#success-message")).to_have_text("")
    assert token_in_storage(auth_page) is None
    assert len(stored_users(database_engine)) == 1


# ---- negative tests: login -------------------------------------------------


def click_login_and_get_response(page):
    with page.expect_response(
        lambda response: response.url.endswith("/login") and response.request.method == "POST"
    ) as response_info:
        page.click("#login-form button[type=submit]")
    return response_info.value


def test_login_with_the_wrong_password_shows_an_error(auth_page, live_server):
    email = unique_email()
    create_user_through_the_api(auth_page, live_server, email)
    fill_login(auth_page, email, "wrong-password")

    response = click_login_and_get_response(auth_page)

    assert response.status == 401
    expect(auth_page.locator("#error-message")).to_have_text("Invalid email or password.")
    expect(auth_page.locator("#success-message")).to_have_text("")
    expect(auth_page.locator("#logout-button")).to_be_hidden()
    assert token_in_storage(auth_page) is None


def test_login_with_an_unknown_user_shows_the_same_error(auth_page):
    fill_login(auth_page, unique_email(), PASSWORD)

    response = click_login_and_get_response(auth_page)

    assert response.status == 401
    expect(auth_page.locator("#error-message")).to_have_text("Invalid email or password.")
    assert token_in_storage(auth_page) is None


LOGIN_PROBLEMS = [
    ("not-an-email", PASSWORD, "email-error", "Enter a valid email address."),
    ("", PASSWORD, "email-error", "Enter a valid email address."),
    ("alice@example.com", "", "password-error", "Enter your password."),
]


@pytest.mark.parametrize("email, password, error_id, message", LOGIN_PROBLEMS)
def test_login_shows_client_side_errors(auth_page, email, password, error_id, message):
    posts = record_posts(auth_page)
    submit_login(auth_page, email, password)

    expect(auth_page.locator(f"#{error_id}")).to_have_text(message)
    assert posts == []
    assert token_in_storage(auth_page) is None
