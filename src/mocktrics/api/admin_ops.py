"""Admin-only routes for Interview Agent policy and Operations & Monitoring."""

from time import time

from fastapi import APIRouter, Depends, HTTPException
from pydantic import Field

from mocktrics.config import Runtime
from mocktrics.interview.policy import AgentPolicy, AgentPolicyStore, LevelPolicy
from mocktrics.operations.store import (
    IssueReport,
    OperationsOverview,
    OperationsStore,
    ReportStatus,
)
from mocktrics.profiling.roles import RolePolicy, RoleStore

from .accounts import Input, require_admin

router = APIRouter(prefix="/admin", dependencies=[Depends(require_admin)])


class UpdateAgentPolicy(Input):
    intern: LevelPolicy
    junior: LevelPolicy


class UpdateReport(Input):
    status: ReportStatus
    admin_note: str = Field(default="", max_length=1000)


@router.get("/profile-roles")
def read_profile_roles() -> RolePolicy:
    return RoleStore(Runtime().mocktrics_runtime_dir).read()


@router.put("/profile-roles")
def write_profile_roles(body: RolePolicy) -> RolePolicy:
    RoleStore(Runtime().mocktrics_runtime_dir).save(body)
    return body


@router.get("/agent-policy")
def read_agent_policy() -> AgentPolicy:
    return AgentPolicyStore(Runtime().mocktrics_runtime_dir).read()


@router.put("/agent-policy")
def write_agent_policy(body: UpdateAgentPolicy) -> AgentPolicy:
    if body.intern.level != "intern" or body.junior.level != "junior":
        raise HTTPException(422, "Cấu hình phải tương ứng cấp độ Intern và Junior.")
    policy = AgentPolicy(intern=body.intern, junior=body.junior)
    return AgentPolicyStore(Runtime().mocktrics_runtime_dir).save(policy, time())


@router.get("/operations")
def read_operations() -> OperationsOverview:
    return OperationsStore(Runtime().mocktrics_runtime_dir).overview(time())


@router.patch("/reports/{report_id}")
def resolve_report(report_id: str, body: UpdateReport) -> IssueReport:
    updated = OperationsStore(Runtime().mocktrics_runtime_dir).update_report(
        report_id,
        status=body.status,
        admin_note=body.admin_note.strip(),
        now=time(),
    )
    if updated is None:
        raise HTTPException(404, "Không tìm thấy báo lỗi.")
    return updated
