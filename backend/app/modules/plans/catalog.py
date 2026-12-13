"""Subscription plans: limits and features. Change the numbers here.

`None` means unlimited. Prices are shown in the app only; no payment is taken
(paid plans are switched on with licence codes, see app/modules/plans/licences.py).
"""
from dataclasses import dataclass, field
from typing import Optional


@dataclass(frozen=True)
class Plan:
    key: str
    name: str
    price_bdt_month: int
    summary: str
    limits: dict[str, Optional[int]] = field(default_factory=dict)
    features: dict[str, bool] = field(default_factory=dict)


LIMIT_LABELS = {
    "members": "Members",
    "active_projects": "Active projects",
    "ai_actions_per_month": "AI actions per month",
    "handovers_per_month": "Handovers per month",
    "storage_mb": "File storage (MB)",
}
FEATURE_LABELS = {
    "custom_roles": "Custom roles and permissions",
    "mcp_access": "MCP server access (use AgentAxis tools from other AI apps)",
    "api_tokens": "Personal API tokens",
    "data_export": "Export all workspace data",
}

PLANS: dict[str, Plan] = {
    "free": Plan(
        key="free", name="Free", price_bdt_month=0,
        summary="For trying AgentAxis with a small team.",
        limits={"members": 5, "active_projects": 2, "ai_actions_per_month": 50,
                "handovers_per_month": 3, "storage_mb": 1024},
        features={"custom_roles": False, "mcp_access": False, "api_tokens": False, "data_export": True},
    ),
    "pro": Plan(
        key="pro", name="Pro", price_bdt_month=3000,
        summary="One delivery team of up to 15 people.",
        limits={"members": 15, "active_projects": None, "ai_actions_per_month": 2000,
                "handovers_per_month": None, "storage_mb": 10 * 1024},
        features={"custom_roles": True, "mcp_access": True, "api_tokens": True, "data_export": True},
    ),
    "business": Plan(
        key="business", name="Business", price_bdt_month=9000,
        summary="Several teams in one agency.",
        limits={"members": 50, "active_projects": None, "ai_actions_per_month": 10000,
                "handovers_per_month": None, "storage_mb": 50 * 1024},
        features={"custom_roles": True, "mcp_access": True, "api_tokens": True, "data_export": True},
    ),
}
FREE = PLANS["free"]
