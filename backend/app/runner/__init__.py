"""Execution runner primitives.

HTTP and Playwright executors will implement StepExecutor in later milestones.
"""

from app.runner.base import StepExecutor, StepResult

__all__ = ["StepExecutor", "StepResult"]
