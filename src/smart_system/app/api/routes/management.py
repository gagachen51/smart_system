"""HTTP routes for account, course and roster management (stage 4)."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import JSONResponse

from ....core.auth.models import AuthSession
from ....core.http.deps import client_ip, get_session, read_engine, write_engine
from ....core.http.responses import success
from ...domain.engine.app_engine import AppEngine
from ..schemas_content import (
    AccountCreateIn,
    CourseCreateIn,
    CourseUpdateIn,
    MemberIn,
    RosterImportIn,
)

router = APIRouter(tags=["management"])


@router.get("/accounts", summary="List accounts")
def list_accounts(
    session: AuthSession = Depends(get_session),
    engine: AppEngine = Depends(read_engine),
) -> JSONResponse:
    return success({"accounts": engine.list_accounts(session.account.id)})


@router.post("/accounts", status_code=201, summary="Create an account with its role profile")
def create_account(
    payload: AccountCreateIn,
    request: Request,
    session: AuthSession = Depends(get_session),
    engine: AppEngine = Depends(write_engine),
) -> JSONResponse:
    data = engine.create_account(
        session.account.id,
        account=payload.account,
        role=payload.role,
        display_name=payload.display_name,
        password=payload.password,
        must_change_password=payload.must_change_password,
        now=datetime.now(),
        ip=client_ip(request),
    )
    return success(data, "Account created", status_code=201)


@router.post("/courses", status_code=201, summary="Create a course")
def create_course(
    payload: CourseCreateIn,
    request: Request,
    session: AuthSession = Depends(get_session),
    engine: AppEngine = Depends(write_engine),
) -> JSONResponse:
    data = engine.create_course(
        session.account.id,
        code=payload.code,
        name=payload.name,
        term=payload.term,
        visibility=payload.visibility,
        schedule=payload.schedule,
        now=datetime.now(),
        ip=client_ip(request),
    )
    return success(data, "Course created", status_code=201)


@router.put("/courses/{course_id}", summary="Update a course")
def update_course(
    course_id: int,
    payload: CourseUpdateIn,
    request: Request,
    session: AuthSession = Depends(get_session),
    engine: AppEngine = Depends(write_engine),
) -> JSONResponse:
    data = engine.update_course(
        session.account.id,
        course_id=course_id,
        name=payload.name,
        term=payload.term,
        visibility=payload.visibility,
        schedule=payload.schedule,
        now=datetime.now(),
        ip=client_ip(request),
    )
    return success(data, "Course updated")


@router.get("/courses/{course_id}/members", summary="List course members")
def list_members(
    course_id: int,
    session: AuthSession = Depends(get_session),
    engine: AppEngine = Depends(read_engine),
) -> JSONResponse:
    return success({"members": engine.list_members(session.account.id, course_id)})


@router.post("/courses/{course_id}/members", status_code=201, summary="Add a course member")
def add_member(
    course_id: int,
    payload: MemberIn,
    request: Request,
    session: AuthSession = Depends(get_session),
    engine: AppEngine = Depends(write_engine),
) -> JSONResponse:
    data = engine.add_member(
        session.account.id,
        course_id=course_id,
        account_id=payload.account_id,
        relation=payload.relation,
        now=datetime.now(),
        ip=client_ip(request),
    )
    return success(data, "Member added", status_code=201)


@router.delete("/courses/{course_id}/members", summary="Remove a course member")
def remove_member(
    course_id: int,
    request: Request,
    account_id: str = Query(min_length=1, max_length=64),
    relation: str = Query(min_length=1, max_length=16),
    session: AuthSession = Depends(get_session),
    engine: AppEngine = Depends(write_engine),
) -> JSONResponse:
    data = engine.remove_member(
        session.account.id,
        course_id=course_id,
        account_id=account_id,
        relation=relation,
        now=datetime.now(),
        ip=client_ip(request),
    )
    return success(data, "Member removed")


@router.post("/courses/{course_id}/roster", summary="Import a course roster")
def import_roster(
    course_id: int,
    payload: RosterImportIn,
    request: Request,
    session: AuthSession = Depends(get_session),
    engine: AppEngine = Depends(write_engine),
) -> JSONResponse:
    entries: list[dict[str, Any]] = [item.model_dump() for item in payload.members]
    data = engine.import_roster(
        session.account.id,
        course_id=course_id,
        entries=entries,
        now=datetime.now(),
        ip=client_ip(request),
    )
    return success(data, "Roster imported")
