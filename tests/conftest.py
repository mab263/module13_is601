
# tests/e2e/conftest.py

import subprocess
import time
import pytest
import requests
import sys


@pytest.fixture(scope="session")
def fastapi_server():
    """
    Start the FastAPI server before E2E tests and stop it afterward.
    """
    fastapi_process = subprocess.Popen(
        [sys.executable, "main.py"]
    )

    server_url = "http://127.0.0.1:8000/"
    timeout = 30
    start_time = time.time()
    server_up = False

    print("Starting FastAPI server...")

    while time.time() - start_time < timeout:
        try:
            response = requests.get(server_url, timeout=2)
            if response.status_code == 200:
                server_up = True
                print("FastAPI server is up and running.")
                break
        except requests.exceptions.ConnectionError:
            pass

        time.sleep(1)

    if not server_up:
        fastapi_process.kill()
        fastapi_process.wait()
        raise RuntimeError(
            f"FastAPI server failed to start within {timeout} seconds."
        )

    yield

    print("Shutting down FastAPI server...")
    fastapi_process.terminate()
    fastapi_process.wait()
    print("FastAPI server has been terminated.")


@pytest.fixture(scope="session")
def e2e_browser(browser):
    """Reuse the shared Chromium browser from the root conftest."""
    return browser

@pytest.fixture(scope="function")
def page(e2e_browser):
    """Create a new browser page for each test."""
    page = e2e_browser.new_page()
    yield page
    page.close()