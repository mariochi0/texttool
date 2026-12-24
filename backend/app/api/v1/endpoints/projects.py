from fastapi import APIRouter

from app.api.deps import not_implemented

router = APIRouter()


@router.get("/projects")
async def list_projects():
    not_implemented("list projects")


@router.post("/projects")
async def create_project():
    not_implemented("create project")


@router.get("/projects/{project_id}")
async def get_project(project_id: str):
    not_implemented("get project")


@router.patch("/projects/{project_id}")
async def update_project(project_id: str):
    not_implemented("update project")


@router.post("/projects/{project_id}/archive")
async def archive_project(project_id: str):
    not_implemented("archive project")


@router.get("/projects/{project_id}/members")
async def list_project_members(project_id: str):
    not_implemented("list project members")


@router.post("/projects/{project_id}/members")
async def add_project_member(project_id: str):
    not_implemented("add project member")


@router.patch("/projects/{project_id}/members/{user_id}")
async def update_project_member(project_id: str, user_id: str):
    not_implemented("update project member")


@router.delete("/projects/{project_id}/members/{user_id}")
async def remove_project_member(project_id: str, user_id: str):
    not_implemented("remove project member")


@router.get("/projects/{project_id}/modules")
async def list_modules(project_id: str):
    not_implemented("list modules")


@router.post("/projects/{project_id}/modules")
async def create_module(project_id: str):
    not_implemented("create module")


@router.patch("/modules/{module_id}")
async def update_module(module_id: str):
    not_implemented("update module")


@router.delete("/modules/{module_id}")
async def delete_module(module_id: str):
    not_implemented("delete module")
