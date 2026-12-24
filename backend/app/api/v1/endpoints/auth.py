from fastapi import APIRouter

from app.api.deps import not_implemented

router = APIRouter()


@router.post("/login")
async def login():
    not_implemented("local login")


@router.post("/logout")
async def logout():
    not_implemented("logout")


@router.get("/me")
async def get_me():
    not_implemented("current user")


@router.post("/change-password")
async def change_password():
    not_implemented("change password")
