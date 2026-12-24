from fastapi import APIRouter

from app.api.deps import not_implemented

router = APIRouter()


@router.get("/projects/{project_id}/tokens")
async def list_tokens(project_id: str):
    not_implemented("list tokens")


@router.post("/projects/{project_id}/tokens")
async def create_token(project_id: str):
    not_implemented("create token")


@router.delete("/tokens/{token_id}")
async def revoke_token(token_id: str):
    not_implemented("revoke token")


@router.get("/projects/{project_id}/notification-channels")
async def list_notification_channels(project_id: str):
    not_implemented("list notification channels")


@router.post("/projects/{project_id}/notification-channels")
async def create_notification_channel(project_id: str):
    not_implemented("create notification channel")


@router.patch("/notification-channels/{channel_id}")
async def update_notification_channel(channel_id: str):
    not_implemented("update notification channel")


@router.delete("/notification-channels/{channel_id}")
async def delete_notification_channel(channel_id: str):
    not_implemented("delete notification channel")


@router.get("/projects/{project_id}/audit-logs")
async def list_project_audit_logs(project_id: str):
    not_implemented("list project audit logs")


@router.get("/audit-logs")
async def list_audit_logs():
    not_implemented("list audit logs")
