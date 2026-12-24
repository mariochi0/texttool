"""SQLAlchemy models are added here by domain.

Planned domains follow docs/data-model.md:
- users, project_members, projects, api_tokens, audit_logs
- modules, environments, variables
- api_definitions, ui_elements, ui_element_versions
- test_cases, case_versions
- test_plans, plan_cases, test_runs, executions, step_results, artifacts, defect_links
- ai_suggestions, ai_configs, ai_eval_samples, notification_channels
"""

from app.db.base import Base

__all__ = ["Base"]
