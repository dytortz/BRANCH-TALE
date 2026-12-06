"""D7：作者端路由。只做校验、渲染与跳转，业务在 services/author.py。"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlmodel import Session

from app.db import get_session
from app.services import author as author_service
from app.services import forms
from app.templating import templates

router = APIRouter(prefix="/author", tags=["author"])


def _redirect(url: str) -> RedirectResponse:
    return RedirectResponse(url=url, status_code=303)


def _int_or(value: str | None, default: int) -> int:
    try:
        return int(value) if value is not None else default
    except (TypeError, ValueError):
        return default


def _node_or_404(session: Session, node_id: str):
    node = author_service.get_node(session, node_id)
    if node is None:
        raise HTTPException(status_code=404, detail="node not found")
    return node


def _choice_or_404(session: Session, choice_id: str):
    choice = author_service.get_choice(session, choice_id)
    if choice is None:
        raise HTTPException(status_code=404, detail="choice not found")
    return choice


@router.get("", response_class=HTMLResponse)
@router.get("/", response_class=HTMLResponse, include_in_schema=False)
def workbench(request: Request, session: Session = Depends(get_session)):
    stories = author_service.workbench(session)
    return templates.TemplateResponse(
        request, "author/author.html", {"stories": stories}
    )


@router.get("/stories/{story_id}", response_class=HTMLResponse)
def story_nodes(
    request: Request, story_id: str, session: Session = Depends(get_session)
):
    story = author_service.get_story(session, story_id)
    if story is None:
        raise HTTPException(status_code=404, detail="story not found")
    rows = author_service.node_rows(session, story_id)
    return templates.TemplateResponse(
        request, "author/nodes.html", {"story": story, "rows": rows}
    )


@router.get("/stories/{story_id}/nodes/new", response_class=HTMLResponse)
def new_node_form(
    request: Request, story_id: str, session: Session = Depends(get_session)
):
    story = author_service.get_story(session, story_id)
    if story is None:
        raise HTTPException(status_code=404, detail="story not found")
    return templates.TemplateResponse(
        request,
        "author/node_form.html",
        {
            "story": story,
            "node": None,
            "mode": "new",
            "statuses": author_service.STATUSES,
            "labels": author_service.STATUS_LABELS,
            "choices": [],
            "nodes": [],
            "error": None,
        },
    )


@router.post("/stories/{story_id}/nodes/new")
async def create_node(
    request: Request, story_id: str, session: Session = Depends(get_session)
):
    story = author_service.get_story(session, story_id)
    if story is None:
        raise HTTPException(status_code=404, detail="story not found")

    data = await forms.read_form(request)
    try:
        node = author_service.create_node(
            session,
            story_id,
            chapter=_int_or(data.get("chapter"), 1),
            title=data.get("title", ""),
            content=data.get("content", ""),
            status=data.get("status", "draft"),
        )
    except ValueError as exc:
        return templates.TemplateResponse(
            request,
            "author/node_form.html",
            {
                "story": story,
                "node": None,
                "mode": "new",
                "statuses": author_service.STATUSES,
                "labels": author_service.STATUS_LABELS,
                "choices": [],
                "nodes": [],
                "error": str(exc),
                "form": data,
            },
            status_code=400,
        )
    return _redirect(f"/author/nodes/{node.id}/edit")


@router.get("/nodes/{node_id}/edit", response_class=HTMLResponse)
def edit_node_form(
    request: Request, node_id: str, session: Session = Depends(get_session)
):
    node = _node_or_404(session, node_id)
    story = author_service.get_story(session, node.story_id)
    return templates.TemplateResponse(
        request,
        "author/node_form.html",
        {
            "story": story,
            "node": node,
            "mode": "edit",
            "statuses": author_service.STATUSES,
            "labels": author_service.STATUS_LABELS,
            "choices": author_service.choice_rows(session, node_id),
            "nodes": author_service.list_nodes(session, node.story_id),
            "error": None,
            "saved": request.query_params.get("saved") == "1",
        },
    )


@router.post("/nodes/{node_id}/edit")
async def update_node(
    request: Request, node_id: str, session: Session = Depends(get_session)
):
    node = _node_or_404(session, node_id)
    data = await forms.read_form(request)
    try:
        author_service.update_node(
            session,
            node,
            chapter=_int_or(data.get("chapter"), node.chapter),
            title=data.get("title", ""),
            content=data.get("content", ""),
            status=data.get("status", node.status),
        )
    except ValueError as exc:
        story = author_service.get_story(session, node.story_id)
        return templates.TemplateResponse(
            request,
            "author/node_form.html",
            {
                "story": story,
                "node": node,
                "mode": "edit",
                "statuses": author_service.STATUSES,
                "labels": author_service.STATUS_LABELS,
                "choices": author_service.choice_rows(session, node_id),
                "nodes": author_service.list_nodes(session, node.story_id),
                "error": str(exc),
                "form": data,
            },
            status_code=400,
        )
    return _redirect(f"/author/nodes/{node.id}/edit?saved=1")


@router.get("/nodes/{node_id}/choices/new", response_class=HTMLResponse)
def new_choice_form(
    request: Request, node_id: str, session: Session = Depends(get_session)
):
    node = _node_or_404(session, node_id)
    return templates.TemplateResponse(
        request,
        "author/choice_form.html",
        {
            "node": node,
            "choice": None,
            "mode": "new",
            "nodes": author_service.list_nodes(session, node.story_id),
            "error": None,
        },
    )


@router.post("/nodes/{node_id}/choices/new")
async def create_choice(
    request: Request, node_id: str, session: Session = Depends(get_session)
):
    node = _node_or_404(session, node_id)
    data = await forms.read_form(request)
    try:
        author_service.create_choice(
            session,
            node,
            text=data.get("text", ""),
            next_node_id=data.get("next_node_id") or None,
            sort_order=_int_or(data.get("sort_order"), 0) or None,
        )
    except ValueError as exc:
        return templates.TemplateResponse(
            request,
            "author/choice_form.html",
            {
                "node": node,
                "choice": None,
                "mode": "new",
                "nodes": author_service.list_nodes(session, node.story_id),
                "error": str(exc),
                "form": data,
            },
            status_code=400,
        )
    return _redirect(f"/author/nodes/{node.id}/edit")


@router.get("/choices/{choice_id}/edit", response_class=HTMLResponse)
def edit_choice_form(
    request: Request, choice_id: str, session: Session = Depends(get_session)
):
    choice = _choice_or_404(session, choice_id)
    node = _node_or_404(session, choice.node_id)
    return templates.TemplateResponse(
        request,
        "author/choice_form.html",
        {
            "node": node,
            "choice": choice,
            "mode": "edit",
            "nodes": author_service.list_nodes(session, node.story_id),
            "error": None,
        },
    )


@router.post("/choices/{choice_id}/edit")
async def update_choice(
    request: Request, choice_id: str, session: Session = Depends(get_session)
):
    choice = _choice_or_404(session, choice_id)
    node = _node_or_404(session, choice.node_id)
    data = await forms.read_form(request)
    try:
        author_service.update_choice(
            session,
            choice,
            text=data.get("text", ""),
            next_node_id=data.get("next_node_id") or None,
            sort_order=_int_or(data.get("sort_order"), choice.sort_order),
        )
    except ValueError as exc:
        return templates.TemplateResponse(
            request,
            "author/choice_form.html",
            {
                "node": node,
                "choice": choice,
                "mode": "edit",
                "nodes": author_service.list_nodes(session, node.story_id),
                "error": str(exc),
                "form": data,
            },
            status_code=400,
        )
    return _redirect(f"/author/nodes/{node.id}/edit")


@router.post("/choices/{choice_id}/delete")
async def delete_choice(
    choice_id: str, session: Session = Depends(get_session)
):
    choice = _choice_or_404(session, choice_id)
    node_id = choice.node_id
    author_service.delete_choice(session, choice)
    return _redirect(f"/author/nodes/{node_id}/edit")