"""SQLAlchemy models for the unified test platform."""

from app.db.base import Base
from app.models.ai import AiConfig, AiEvalSample, AiSuggestion
from app.models.api_definition import ApiDefinition
from app.models.audit import AuditLog
from app.models.environment import Environment
from app.models.execution import (
    Artifact,
    DefectLink,
    Execution,
    StepResult,
    TestRun,
)
from app.models.module import Module
from app.models.notification import NotificationChannel
from app.models.project import Project
from app.models.test_case import CaseVersion, TestCase
from app.models.test_plan import PlanCase, TestPlan
from app.models.token import ApiToken
from app.models.ui_element import UiElement, UiElementVersion
from app.models.user import ProjectMember, User
from app.models.variable import Variable

__all__ = [
    "ApiDefinition",
    "ApiToken",
    "Artifact",
    "AuditLog",
    "AiConfig",
    "AiEvalSample",
    "AiSuggestion",
    "Base",
    "CaseVersion",
    "DefectLink",
    "Environment",
    "Execution",
    "Module",
    "NotificationChannel",
    "PlanCase",
    "Project",
    "ProjectMember",
    "StepResult",
    "TestCase",
    "TestPlan",
    "TestRun",
    "UiElement",
    "UiElementVersion",
    "User",
    "Variable",
]
