"""Company configuration: the founder-owned source of truth for org, authority and budgets.

Config is read-only at runtime. No tool exists that lets an agent mutate it, which is
how "agents cannot raise their own permissions" is enforced structurally.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Literal, Optional

import yaml
from pydantic import BaseModel, Field, model_validator

ROOT = Path(__file__).resolve().parents[2]
COMPANIES_DIR = ROOT / "companies"
PLAYBOOKS_DIR = ROOT / "playbooks"

Classification = Literal["public", "internal", "confidential", "customer_confidential"]
CLASS_RANK = {"public": 0, "internal": 1, "confidential": 2, "customer_confidential": 3}
Tier = Literal["routine", "standard", "complex"]


class FocusArea(BaseModel):
    id: str
    name: str
    keywords: list[str]


class Objective(BaseModel):
    id: str
    title: str
    metric: str
    target: Optional[float] = None  # None = founder has not set a target yet
    owner_agent: str
    status: Literal["active", "paused", "done"] = "active"


class Agent(BaseModel):
    id: str
    title: str
    department: str
    reports_to: str
    status: Literal["active", "planned", "suspended"] = "planned"
    max_autonomy: int = Field(1, ge=1, le=3)  # level 4 always belongs to a human
    clearance: Classification = "internal"
    monthly_budget_usd: float = 0.0
    default_tier: Tier = "routine"
    tools: list[str] = []
    responsibilities: list[str] = []
    kpis: list[str] = []
    escalates_to: str = "founder"
    runtime: str = "default"


class Schedule(BaseModel):
    id: str
    kind: str
    agent: str
    every: Literal["hourly", "daily", "weekly"]
    payload: dict = {}


class ConflictOfInterest(BaseModel):
    restricted_industries: list[str] = []
    restricted_orgs: list[str] = []


class Policies(BaseModel):
    approval_expiry_hours: int = 72
    qualification_threshold: int = 60
    founder_capacity_hours_per_week: Optional[float] = None
    max_task_attempts: int = 3
    max_delegation_depth: int = 4
    max_tasks_per_cycle: int = 50
    conflict_of_interest: ConflictOfInterest = ConflictOfInterest()
    regulated_data_terms: list[str] = []


class RateCard(BaseModel):
    """Founder-set commercial assumptions. Absent = revenue is reported as 'not estimated'."""
    day_rate_usd: float
    source: str  # who set it and when


class Budgets(BaseModel):
    company_monthly_usd: float
    departments: dict[str, float] = {}


class Company(BaseModel):
    id: str
    name: str
    synthetic: bool = False
    founder_name: str
    focus_areas: list[FocusArea]
    objectives: list[Objective]
    budgets: Budgets
    policies: Policies = Policies()
    rate_card: Optional[RateCard] = None
    departments: dict[str, str]
    agents: list[Agent]
    schedules: list[Schedule] = []
    model_tiers: dict[str, str] = {
        "routine": "claude-haiku-5-5",
        "standard": "claude-sonnet-5-5",
        "complex": "claude-opus-5-5",
    }

    @model_validator(mode="after")
    def _check(self):
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]{1,48}", self.id):
            raise ValueError(f"invalid company id {self.id!r}")
        ids = {a.id for a in self.agents}
        if len(ids) != len(self.agents):
            raise ValueError("duplicate agent ids")
        for a in self.agents:
            if a.reports_to != "founder" and a.reports_to not in ids:
                raise ValueError(f"{a.id} reports to unknown {a.reports_to}")
            if a.department not in self.departments:
                raise ValueError(f"{a.id} in unknown department {a.department}")
            if a.department == "governance" and a.reports_to != "founder":
                raise ValueError("governance agents must report to the founder (independence)")
        return self

    def agent(self, agent_id: str) -> Optional[Agent]:
        return next((a for a in self.agents if a.id == agent_id), None)

    def active_agents(self) -> list[Agent]:
        return [a for a in self.agents if a.status == "active"]


def load_company(company_id: str, companies_dir: Path | None = None) -> Company:
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{1,48}", company_id):
        raise ValueError(f"invalid company id {company_id!r}")
    path = (companies_dir or COMPANIES_DIR) / company_id / "company.yaml"
    company = Company.model_validate(yaml.safe_load(path.read_text()))
    if company.id != company_id:
        raise ValueError("company id does not match its directory")
    return company


def list_companies(companies_dir: Path | None = None) -> list[str]:
    d = companies_dir or COMPANIES_DIR
    return sorted(p.parent.name for p in d.glob("*/company.yaml") if not p.parent.name.startswith("_"))


def load_playbook(name: str) -> dict:
    return yaml.safe_load((PLAYBOOKS_DIR / name).read_text())
