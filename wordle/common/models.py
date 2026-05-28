from dataclasses import dataclass, field
from typing import List, Optional


@dataclass
class User:
    username: str
    password_hash: str
    created_at: Optional[str] = None
    last_login: Optional[str] = None


@dataclass
class GameSession:
    username: str
    target_word: str
    attempts: List[str] = field(default_factory=list)
    max_attempts: int = 6
    won: bool = False
    finished: bool = False
    surrendered: bool = False


@dataclass
class FriendRequest:
    id: Optional[int]
    sender: str
    receiver: str
    status: str = "pending"
    created_at: Optional[str] = None
    responded_at: Optional[str] = None


@dataclass
class FriendChallenge:
    id: Optional[int]
    sender: str
    receiver: str
    target_word: str
    attempts: List[dict] = field(default_factory=list)
    max_attempts: int = 6
    won: bool = False
    finished: bool = False
    surrendered: bool = False
    created_at: Optional[str] = None
    solved_at: Optional[str] = None
    solved_attempts: Optional[int] = None