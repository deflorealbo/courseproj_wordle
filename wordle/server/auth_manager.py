from typing import Optional, Tuple

from common.security import hash_password
from server.database import UserDatabase


class AuthManager:
    def __init__(self, database: Optional[UserDatabase] = None) -> None:
        self.db = database or UserDatabase()

    def register(self, username: str, password: str) -> Tuple[bool, str]:
        username = username.strip()

        if len(username) < 3:
            return False, "Логин должен быть не короче 3 символов"
        if len(password) < 4:
            return False, "Пароль должен быть не короче 4 символов"

        password_record = hash_password(password)
        return self.db.create_user(username, password_record)

    def login(self, username: str, password: str) -> Tuple[bool, str]:
        username = username.strip()

        if not username or not password:
            return False, "Логин и пароль не должны быть пустыми"

        return self.db.verify_user(username, password)