"""Pages served to the browser: the registration and login forms."""

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

router = APIRouter(include_in_schema=False)  # pages are not API endpoints
templates = Jinja2Templates(directory="templates")


@router.get("/register", response_class=HTMLResponse)
def register_page(request: Request):
    """The registration form. The form itself posts to POST /register."""
    return templates.TemplateResponse(request, "register.html")


@router.get("/login", response_class=HTMLResponse)
def login_page(request: Request):
    """The login form. The form itself posts to POST /login."""
    return templates.TemplateResponse(request, "login.html")
