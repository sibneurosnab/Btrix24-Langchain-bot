#!/usr/bin/env python3
"""Утилита для создания пользователей и JWT токенов для LangChain Bot."""

import argparse
import asyncio
from datetime import timedelta

import bcrypt
import redis.asyncio as redis
from app.models.common import Role  # type: ignore


def create_jwt_token(username: str, scopes: list[Role] | None = None) -> str:
    """Создаёт JWT токен для пользователя."""
    try:
        from datetime import datetime

        from app.config import settings
        from jose import jwt

        if scopes is None:
            scopes = ["employee"]

        expire = datetime.utcnow() + timedelta(hours=24)
        data = {"sub": username, "scopes": scopes, "exp": expire}
        return jwt.encode(data, settings.JWT_SECRET_KEY, algorithm="HS256")
    except ImportError:
        print(
            "❌ Для генерации JWT нужно установить: pip install python-jose[cryptography]"
        )
        return ""


async def create_user(redis_client, username: str, password: str, scopes: list[Role]):
    """Создает пользователя в Redis."""
    # Проверяем, существует ли пользователь
    exists = await redis_client.exists(f"user:{username}:password")
    if exists:
        print(f"❌ Пользователь '{username}' уже существует")
        return False

    # Хешируем пароль
    password_hash = bcrypt.hashpw(password.encode(), bcrypt.gensalt())

    # Сохраняем в Redis
    await redis_client.set(f"user:{username}:password", password_hash.decode())
    await redis_client.set(f"user:{username}:scopes", ",".join(scopes))

    print(f"✅ Создан пользователь '{username}' с правами: {scopes}")
    return True


async def list_users(redis_client):
    """Показывает список пользователей."""
    # Ищем все ключи пользователей
    pattern = "user:*:password"
    users = []

    async for key in redis_client.scan_iter(pattern):
        username = key.split(":")[1]
        scopes_str = await redis_client.get(f"user:{username}:scopes") or "employee"
        scopes = scopes_str.split(",")
        users.append((username, scopes))

    if users:
        print("\n📋 Список пользователей:")
        print("-" * 40)
        for username, scopes in sorted(users):
            print(f"👤 {username:15} | Права: {', '.join(scopes)}")
    else:
        print("\n📭 Нет пользователей в системе")


async def delete_user(redis_client, username: str):
    """Удаляет пользователя из Redis."""
    deleted = await redis_client.delete(
        f"user:{username}:password", f"user:{username}:scopes"
    )

    if deleted == 0:
        print(f"❌ Пользователь '{username}' не найден")
        return False

    print(f"✅ Пользователь '{username}' удален")
    return True


async def main():
    parser = argparse.ArgumentParser(
        description="Управление пользователями LangChain Bot"
    )
    subparsers = parser.add_subparsers(dest="command", help="Команды")

    # Команда создания пользователя
    create_parser = subparsers.add_parser("create", help="Создать пользователя")
    create_parser.add_argument("username", help="Имя пользователя")
    create_parser.add_argument("password", help="Пароль")
    create_parser.add_argument(
        "--scopes",
        nargs="+",
        choices=["admin", "director", "employee"],
        default=["employee"],
        help="Права пользователя",
    )

    # Команда создания админа
    admin_parser = subparsers.add_parser("create-admin", help="Создать администратора")
    admin_parser.add_argument("username", help="Имя администратора")
    admin_parser.add_argument("password", help="Пароль")

    # Команда списка пользователей
    subparsers.add_parser("list", help="Показать всех пользователей")

    # Команда удаления пользователя
    delete_parser = subparsers.add_parser("delete", help="Удалить пользователя")
    delete_parser.add_argument("username", help="Имя пользователя")

    # Команда генерации токена
    token_parser = subparsers.add_parser("token", help="Сгенерировать JWT токен")
    token_parser.add_argument("username", help="Имя пользователя")
    token_parser.add_argument(
        "--scopes",
        nargs="+",
        choices=["admin", "director", "employee"],
        default=["employee"],
        help="Права в токене",
    )

    args = parser.parse_args()

    if not args.command:
        parser.print_help()
        return

    # Подключаемся к Redis
    try:
        from app.config import settings

        redis_client = redis.from_url(settings.REDIS_URL, decode_responses=True)
        await redis_client.ping()
    except Exception as e:
        print(f"❌ Не удалось подключиться к Redis: {e}")
        print("💡 Убедитесь, что Redis запущен и доступен")
        return

    try:
        if args.command == "create":
            await create_user(redis_client, args.username, args.password, args.scopes)

        elif args.command == "create-admin":
            await create_user(redis_client, args.username, args.password, ["admin"])

        elif args.command == "list":
            await list_users(redis_client)

        elif args.command == "delete":
            await delete_user(redis_client, args.username)

        elif args.command == "token":
            token = create_jwt_token(args.username, args.scopes)
            if token:
                print(f"\n🎫 JWT токен для '{args.username}':")
                print("-" * 60)
                print(token)
                print("-" * 60)
                print("\n📋 Используйте в заголовке:")
                print(f"Authorization: Bearer {token}")

    finally:
        await redis_client.close()


if __name__ == "__main__":
    print("🔐 Управление пользователями LangChain Bot")
    print("=" * 60)
    asyncio.run(main())
