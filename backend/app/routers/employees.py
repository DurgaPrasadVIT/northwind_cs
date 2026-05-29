from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session, select

from ..db import get_session
from ..models import Employee
from ..schemas import EmployeeIn

router = APIRouter(prefix="/employees", tags=["employees"])


@router.get("")
def list_employees(session: Session = Depends(get_session)) -> list[Employee]:
    return list(session.exec(select(Employee)).all())


@router.post("", status_code=201)
def create_employee(body: EmployeeIn, session: Session = Depends(get_session)) -> dict:
    # Plain dict: a `table=True` SQLModel used as a response_model serializes to `{}`.
    if session.get(Employee, body.id):
        raise HTTPException(409, "Employee already exists")
    emp = Employee(**body.model_dump())
    session.add(emp)
    session.commit()
    session.refresh(emp)
    return body.model_dump()
