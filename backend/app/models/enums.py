from enum import StrEnum


class UserStatus(StrEnum):
    ACTIVE = "active"
    DISABLED = "disabled"


class ProjectStatus(StrEnum):
    ACTIVE = "active"
    ARCHIVED = "archived"


class ProjectRole(StrEnum):
    OWNER = "owner"
    MEMBER = "member"
    VIEWER = "viewer"


class VariableScope(StrEnum):
    GLOBAL = "global"
    PROJECT = "project"
    ENV = "env"
    CASE = "case"


class CaseType(StrEnum):
    API = "api"
    UI = "ui"


class CaseStatus(StrEnum):
    DRAFT = "draft"
    IN_REVIEW = "in_review"
    PUBLISHED = "published"
    DEPRECATED = "deprecated"


class CaseSource(StrEnum):
    MANUAL = "manual"
    AI = "ai"
    IMPORT = "import"


class PlanStatus(StrEnum):
    DRAFT = "draft"
    ACTIVE = "active"
    ARCHIVED = "archived"


class ExecutionStatus(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    SUCCESS = "success"
    FAILED = "failed"
    ERROR = "error"
    TIMEOUT = "timeout"
    CANCELED = "canceled"


class TriggerType(StrEnum):
    MANUAL = "manual"
    SCHEDULE = "schedule"
    API = "api"
    WEBHOOK = "webhook"
    CLI = "cli"
    DEBUG = "debug"


class StepStatus(StrEnum):
    SUCCESS = "success"
    FAILED = "failed"
    ERROR = "error"
    SKIPPED = "skipped"
    TIMEOUT = "timeout"


class ArtifactKind(StrEnum):
    SCREENSHOT = "screenshot"
    VIDEO = "video"
    TRACE = "trace"
    LOG = "log"
    RESPONSE = "response"


class AiSuggestionType(StrEnum):
    CASE_DRAFT = "case_draft"
    STEP_DRAFT = "step_draft"
    TRIAGE = "triage"
    TEST_POINTS = "test_points"


class AiSuggestionStatus(StrEnum):
    GENERATED = "generated"
    ACCEPTED = "accepted"
    EDITED = "edited"
    REJECTED = "rejected"


class AuditActorType(StrEnum):
    USER = "user"
    TOKEN = "token"
    SYSTEM = "system"
