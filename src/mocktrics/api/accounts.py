"""Staff authentication and administrator-only account management."""

from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Cookie, Depends, HTTPException, Response
from psycopg.errors import UniqueViolation
from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    StringConstraints,
    model_validator,
)

from mocktrics.accounts import auth, staff
from mocktrics.accounts.database import settings

router = APIRouter()
COOKIE = "mocktrics_session"
Token = Annotated[str | None, Cookie(alias=COOKIE)]
Name = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)
]
Password = Annotated[str, Field(min_length=12, max_length=128, repr=False)]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)


class Credentials(Input):
    email: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=254)
    ]
    password: str = Field(min_length=1, max_length=128, repr=False)


class CreateRecruiter(Input):
    email: EmailStr
    name: Name
    password: Password


class EditRecruiter(Input):
    version: int = Field(ge=1, strict=True)
    name: Name | None = None
    active: bool | None = Field(None, strict=True)
    password: (
        Annotated[str, StringConstraints(min_length=12, max_length=128)] | None
    ) = Field(None, repr=False)

    @model_validator(mode="after")
    def require_change(self):
        if all(value is None for value in (self.name, self.active, self.password)):
            raise ValueError("Missing change")
        return self


class PasswordChange(Input):
    current: Password
    new: Password


class Account(BaseModel):
    id: UUID
    email: str
    name: str
    role: Literal["admin", "recruiter"]


class Recruiter(BaseModel):
    id: UUID
    email: str
    name: str
    active: bool
    version: int
    created_at: datetime
    last_login: datetime | None


def require_user(token: Token = None) -> Account:
    row = auth.current(settings(), token) if token else None
    if not row:
        raise HTTPException(401, "Vui lòng đăng nhập lại.")
    return Account(**row)


User = Annotated[Account, Depends(require_user)]


def require_admin(user: User):
    if user.role != "admin":
        raise HTTPException(403, "Bạn không có quyền quản lý tài khoản.")


@router.post("/session", status_code=204)
def login(body: Credentials, response: Response):
    config = settings()
    token = auth.login(config, body.email.lower(), body.password)
    if not token:
        raise HTTPException(401, "Sai email, mật khẩu hoặc tài khoản tạm bị khóa.")
    response.set_cookie(
        COOKIE,
        token,
        max_age=config.session_hours * 3600,
        httponly=True,
        secure=config.web_origin.startswith("https://"),
        samesite="lax",
        path="/",
    )


@router.get("/session")
def me(user: User) -> Account:
    return user


@router.delete("/session", status_code=204)
def logout(response: Response, token: Token = None):
    if token:
        auth.logout(settings(), token)
    response.delete_cookie(COOKIE, path="/")


@router.post("/password", status_code=204)
def password_change(body: PasswordChange, user: User, response: Response):
    if body.current == body.new:
        raise HTTPException(422, "Mật khẩu mới phải khác mật khẩu hiện tại.")
    if not staff.change_password(settings(), user.id, body.current, body.new):
        raise HTTPException(400, "Mật khẩu hiện tại chưa đúng.")
    response.delete_cookie(COOKIE, path="/")


admin = APIRouter(prefix="/recruiters", dependencies=[Depends(require_admin)])


@admin.get("")
def recruiters() -> list[Recruiter]:
    return [Recruiter(**row) for row in staff.list_recruiters(settings())]


@admin.post("", status_code=204)
def create(body: CreateRecruiter):
    try:
        staff.create(settings(), body.name, body.email.lower(), body.password)
    except UniqueViolation:
        raise HTTPException(409, "Email đã được sử dụng.") from None


@admin.patch("/{account_id}", status_code=204)
def edit(account_id: UUID, body: EditRecruiter):
    if not staff.update(
        settings(), account_id, body.version, body.name, body.active, body.password
    ):
        raise HTTPException(409, "Tài khoản đã thay đổi. Hãy tải lại danh sách.")


router.include_router(admin)
