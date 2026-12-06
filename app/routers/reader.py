from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlmodel import Session

from app.db import get_session
from app.models import Node
from app.services.reader import get_entry_node_id, get_reader_view
from app.services.snapshot import COOKIE_MAX_AGE, COOKIE_NAME, ensure_branch
from app.templating import templates

router = APIRouter()


@router.get("/", include_in_schema=False)
def index(request: Request, session: Session = Depends(get_session)):
    node_id = get_entry_node_id(session)
    if node_id is None:
        return templates.TemplateResponse(request, "empty.html", {}, status_code=404)
    return RedirectResponse(url=f"/read/{node_id}", status_code=307)


@router.get("/read/{node_id}", response_class=HTMLResponse)
def read_node(request: Request, node_id: str, session: Session = Depends(get_session)):
    if session.get(Node, node_id) is None:
        return templates.TemplateResponse(
            request, "not_found.html", {"node_id": node_id}, status_code=404
        )

    ensured = ensure_branch(session, node_id, request.cookies.get(COOKIE_NAME))
    if ensured is None:
        return templates.TemplateResponse(
            request, "not_found.html", {"node_id": node_id}, status_code=404
        )
    branch_id, snap = ensured

    view = get_reader_view(session, node_id, snap)
    if view is None:
        return templates.TemplateResponse(
            request, "not_found.html", {"node_id": node_id}, status_code=404
        )

    response = templates.TemplateResponse(request, "reader.html", {"view": view})
    if request.cookies.get(COOKIE_NAME) != branch_id:
        response.set_cookie(
            COOKIE_NAME,
            branch_id,
            max_age=COOKIE_MAX_AGE,
            httponly=True,
            samesite="lax",
        )
    return response