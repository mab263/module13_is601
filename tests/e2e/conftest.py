"""Fixtures for the browser tests: a real server, a database, and a browser page."""

import os
import re
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

import pytest
from playwright.sync_api import sync_playwright
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url

import app.models  # noqa: F401  (importing registers the tables on Base)
from app.database import Base

PROJECT_ROOT = Path(__file__).resolve().parents[2]
RESULTS_DIR = PROJECT_ROOT / "test-results"
TEST_DATABASE_URL = os.getenv("TEST_DATABASE_URL")
E2E_JWT_SECRET = "e2e-test-secret-key-not-for-production-0123456789"


def free_port() -> int:
    """Ask the operating system for an unused port."""
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def wait_until_ready(base_url, process, log, timeout=30):
    """Wait for /health to answer, or fail with the server's own output."""
    deadline = time.time() + timeout
    while time.time() < deadline and process.poll() is None:
        try:
            with urllib.request.urlopen(f"{base_url}/health", timeout=1) as response:
                if response.status == 200:
                    return
        except OSError:
            pass
        time.sleep(0.2)
    log.seek(0)
    pytest.fail(f"The server did not start:\n{log.read().decode(errors='replace')}")


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    """Remember each test's result, so a fixture can tell whether the test failed."""
    outcome = yield
    setattr(item, f"rep_{call.when}", outcome.get_result())


@pytest.fixture(scope="session")
def database_engine():
    """A connection to the test database, with the tables created."""
    if not TEST_DATABASE_URL:
        if os.getenv("CI"):
            pytest.fail("TEST_DATABASE_URL must be set in CI")
        pytest.skip("TEST_DATABASE_URL is not set")
    if not (make_url(TEST_DATABASE_URL).database or "").endswith("_test"):
        pytest.fail("Refusing to run: the test database name must end in '_test'")

    engine = create_engine(TEST_DATABASE_URL)
    Base.metadata.create_all(engine)
    yield engine
    engine.dispose()


@pytest.fixture(scope="session")
def live_server(database_engine):
    """Run the real app on a free port, connected to the test database."""
    port = free_port()
    base_url = f"http://127.0.0.1:{port}"
    log = tempfile.TemporaryFile()
    process = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "main:app", "--host", "127.0.0.1", "--port", str(port)],
        cwd=PROJECT_ROOT,
        env={**os.environ, "DATABASE_URL": TEST_DATABASE_URL, "JWT_SECRET_KEY": E2E_JWT_SECRET},
        stdout=log,
        stderr=subprocess.STDOUT,
    )
    try:
        wait_until_ready(base_url, process, log)
        yield base_url
    finally:
        process.terminate()
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
        log.close()


@pytest.fixture(scope="module")
def e2e_browser():
    """One Chromium per test module, closed before other test files start their own. Set HEADED=1 to watch it, SLOW_MO=300 to slow it down."""
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(
            headless=os.getenv("HEADED") != "1",
            slow_mo=int(os.getenv("SLOW_MO", "0")),
        )
        yield browser
        browser.close()


@pytest.fixture
def auth_page(e2e_browser, live_server, database_engine, request):
    """A fresh browser context and page for each test, with the users table emptied afterward."""
    context = e2e_browser.new_context(base_url=live_server)
    page = context.new_page()
    yield page

    report = getattr(request.node, "rep_call", None)
    if report is not None and report.failed:
        RESULTS_DIR.mkdir(exist_ok=True)
        name = re.sub(r"[^A-Za-z0-9_.-]", "_", request.node.name)
        page.screenshot(path=str(RESULTS_DIR / f"{name}.png"))
    context.close()

    with database_engine.begin() as connection:
        for table in reversed(Base.metadata.sorted_tables):
            connection.execute(table.delete())
