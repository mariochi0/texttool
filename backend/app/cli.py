import argparse
import asyncio

from sqlalchemy import select

from app.core.security import hash_password
from app.db.session import AsyncSessionLocal, engine
from app.models.user import User


async def create_user(args: argparse.Namespace, *, is_admin: bool) -> None:
    async with AsyncSessionLocal() as db:
        existing = await db.scalar(select(User).where(User.username == args.username))
        if existing is not None:
            print(f"user {args.username!r} already exists")
            return
        user = User(
            username=args.username,
            display_name=args.display_name or args.username,
            email=args.email,
            password_hash=hash_password(args.password),
            is_admin=is_admin,
            status="active",
        )
        db.add(user)
        await db.commit()
        await db.refresh(user)
        role = "admin" if is_admin else "user"
        print(f"{role} created: {user.username} ({user.id})")
    await engine.dispose()


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Unified test platform CLI")
    subparsers = parser.add_subparsers(dest="command", required=True)

    for command, help_text in (
        ("create-admin", "create an admin user"),
        ("create-user", "create a regular user"),
    ):
        sub = subparsers.add_parser(command, help=help_text)
        sub.add_argument("--username", required=True)
        sub.add_argument("--password", required=True)
        sub.add_argument("--email")
        sub.add_argument("--display-name")
    return parser


def main() -> None:
    args = build_parser().parse_args()
    if args.command in {"create-admin", "create-user"}:
        asyncio.run(create_user(args, is_admin=args.command == "create-admin"))


if __name__ == "__main__":
    main()
