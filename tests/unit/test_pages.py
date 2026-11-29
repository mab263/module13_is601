import re

import pytest
from fastapi.testclient import TestClient

import main

client = TestClient(main.app)

PAGES = [("/register", "register-form"), ("/login", "login-form")]


@pytest.mark.parametrize("path, form_id", PAGES)
def test_pages_are_served_as_html(path, form_id):
    response = client.get(path)
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    assert f'id="{form_id}"' in response.text


@pytest.mark.parametrize("path", ["/register", "/login"])
@pytest.mark.parametrize(
    "element_id",
    [
        "email",
        "password",
        "email-error",
        "password-error",
        "error-message",
        "success-message",
        "welcome-message",
        "logout-button",
    ],
)
def test_pages_have_the_expected_elements(path, element_id):
    assert f'id="{element_id}"' in client.get(path).text


@pytest.mark.parametrize("path", ["/register", "/login"])
@pytest.mark.parametrize("field", ["email", "password"])
def test_every_field_has_a_label(path, field):
    assert f'<label for="{field}">' in client.get(path).text


def test_only_the_register_page_asks_to_confirm_the_password():
    assert 'id="confirm-password"' in client.get("/register").text
    assert '<label for="confirm-password">' in client.get("/register").text
    assert 'id="confirm-password"' not in client.get("/login").text


@pytest.mark.parametrize("path", ["/register", "/login"])
def test_forms_leave_validation_to_the_script(path):
    assert "novalidate" in client.get(path).text


@pytest.mark.parametrize("path", ["/register", "/login"])
def test_pages_use_only_external_scripts(path):
    assert re.findall(r"<script(?![^>]*\bsrc=)", client.get(path).text) == []
    assert 'src="/static/auth.js"' in client.get(path).text


@pytest.mark.parametrize("path", ["/register", "/login"])
@pytest.mark.parametrize("link", ["/", "/register", "/login"])
def test_pages_link_to_each_other(path, link):
    assert f'href="{link}"' in client.get(path).text


def test_the_script_is_served():
    response = client.get("/static/auth.js")
    assert response.status_code == 200
    assert "javascript" in response.headers["content-type"]
    assert "localStorage" in response.text


def test_the_stylesheet_is_served():
    response = client.get("/static/styles.css")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/css")


def test_a_missing_static_file_returns_404():
    assert client.get("/static/nope.js").status_code == 404


@pytest.mark.parametrize("path", ["/register", "/login"])
def test_pages_are_not_listed_as_api_endpoints(path):
    methods = client.get("/openapi.json").json()["paths"][path]
    assert set(methods) == {"post"}
