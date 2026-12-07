from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlmodel import Session

from app.db import get_session
from app.models import BranchSnapshot, Node
from app.services import author as author_service
from app.services.reader import (
    get_endings_view,
    get_reader_view,
    get_timeline_view,
)
from app.services.snapshot import (
    COOKIE_MAX_AGE,
    COOKIE_NAME,
    ensure_branch,
    parent_of,
    rollback_to,
)
from app.templating import templates

router = APIRouter()


@router.get("/", include_in_schema=False)
def index(request: Request, session: Session = Depends(get_session)):
    entries = author_service.published_entries(session)
    stats = author_service.author_stats(session)
    return templates.TemplateResponse(
        request, "landing.html", {"entries": entries, "stats": stats}
    )


@router.get("/endings", response_class=HTMLResponse)
def endings(request: Request, session: Session = Depends(get_session)):
    rows = get_endings_view(session, request.cookies.get(COOKIE_NAME))
    return templates.TemplateResponse(request, "endings.html", {"rows": rows})


@router.get("/read/{node_id}/timeline", response_class=HTMLResponse)
def timeline(request: Request, node_id: str, session: Session = Depends(get_session)):
    branch_id = request.cookies.get(COOKIE_NAME)
    if not branch_id:
        return RedirectResponse(url=f"/read/{node_id}", status_code=303)

    view = get_timeline_view(session, branch_id)
    if view is None:
        return templates.TemplateResponse(
            request, "not_found.html", {"node_id": node_id}, status_code=404
        )
    return templates.TemplateResponse(request, "timeline.html", {"view": view})


@router.post("/read/rollback/{snapshot_id}")
def rollback(
    request: Request, snapshot_id: str, session: Session = Depends(get_session)
):
    target = session.get(BranchSnapshot, snapshot_id)
    branch_id = request.cookies.get(COOKIE_NAME)

    # 只允许回退自己这条分支里的快照
    if target is None or not branch_id or target.branch_id != branch_id:
        return templates.TemplateResponse(
            request, "not_found.html", {"node_id": snapshot_id}, status_code=404
        )

    new_branch, snap = rollback_to(session, target)

    response = RedirectResponse(url=f"/read/{snap.node_id}", status_code=303)
    response.set_cookie(
        COOKIE_NAME,
        new_branch,
        max_age=COOKIE_MAX_AGE,
        httponly=True,
        samesite="lax",
    )
    return response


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

    view = get_reader_view(session, node_id, snap, parent_of(session, snap))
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