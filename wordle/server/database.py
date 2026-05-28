from pathlib import Path
import json
import sqlite3
import threading
from datetime import date
from typing import Dict, List, Tuple, Optional
import sys

from common.security import verify_password


def get_app_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[1]


class UserDatabase:
    def __init__(self) -> None:
        db_dir = get_app_dir() / "database"
        db_dir.mkdir(exist_ok=True)
        self.db_path = db_dir / "wordle.db"
        self.lock = threading.Lock()
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self.db_path)

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username TEXT NOT NULL UNIQUE,
                    password_hash TEXT NOT NULL,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    last_login TEXT
                )
                """
            )

            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS friendships (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_a TEXT NOT NULL,
                    user_b TEXT NOT NULL,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    UNIQUE(user_a, user_b)
                )
                """
            )

            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS friend_requests (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    sender TEXT NOT NULL,
                    receiver TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'pending',
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    responded_at TEXT
                )
                """
            )

            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS game_stats (
                    username TEXT PRIMARY KEY,
                    total_games INTEGER NOT NULL DEFAULT 0,
                    wins INTEGER NOT NULL DEFAULT 0,
                    losses INTEGER NOT NULL DEFAULT 0,
                    today_wins INTEGER NOT NULL DEFAULT 0,
                    today_date TEXT NOT NULL DEFAULT ''
                )
                """
            )

            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS friend_challenges (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    sender TEXT NOT NULL,
                    receiver TEXT NOT NULL,
                    target_word TEXT NOT NULL,
                    attempts_json TEXT NOT NULL DEFAULT '[]',
                    max_attempts INTEGER NOT NULL DEFAULT 6,
                    won INTEGER NOT NULL DEFAULT 0,
                    finished INTEGER NOT NULL DEFAULT 0,
                    surrendered INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    solved_at TEXT,
                    solved_attempts INTEGER
                )
                """
            )

            conn.commit()

    def _ensure_stats_row(self, conn: sqlite3.Connection, username: str) -> None:
        today = date.today().isoformat()
        conn.execute(
            """
            INSERT OR IGNORE INTO game_stats
            (username, total_games, wins, losses, today_wins, today_date)
            VALUES (?, 0, 0, 0, 0, ?)
            """,
            (username, today),
        )

    def user_exists(self, username: str) -> bool:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT 1 FROM users WHERE username = ?",
                (username.strip(),),
            ).fetchone()
            return row is not None

    def are_friends(self, username1: str, username2: str) -> bool:
        user_a, user_b = sorted([username1.strip(), username2.strip()])
        with self._connect() as conn:
            row = conn.execute(
                "SELECT 1 FROM friendships WHERE user_a = ? AND user_b = ?",
                (user_a, user_b),
            ).fetchone()
            return row is not None

    def create_user(self, username: str, password_hash: str) -> Tuple[bool, str]:
        username = username.strip()

        with self.lock:
            try:
                with self._connect() as conn:
                    conn.execute(
                        "INSERT INTO users (username, password_hash) VALUES (?, ?)",
                        (username, password_hash),
                    )
                    self._ensure_stats_row(conn, username)
                    conn.commit()
                return True, "Регистрация успешна"
            except sqlite3.IntegrityError:
                return False, "Пользователь с таким логином уже существует"
            except Exception as e:
                return False, f"Ошибка базы данных: {e}"

    def verify_user(self, username: str, password: str) -> Tuple[bool, str]:
        username = username.strip()

        try:
            with self._connect() as conn:
                row = conn.execute(
                    "SELECT password_hash FROM users WHERE username = ?",
                    (username,),
                ).fetchone()

                if row is None:
                    return False, "Пользователь не найден"

                stored_value = row[0]
                if not verify_password(password, stored_value):
                    return False, "Неверный пароль"

                conn.execute(
                    "UPDATE users SET last_login = CURRENT_TIMESTAMP WHERE username = ?",
                    (username,),
                )
                conn.commit()

            return True, "Авторизация успешна"
        except Exception as e:
            return False, f"Ошибка базы данных: {e}"

    def add_friend(self, username: str, friend_username: str) -> Tuple[bool, str]:
        username = username.strip()
        friend_username = friend_username.strip()

        if not friend_username:
            return False, "Укажи имя пользователя"
        if username == friend_username:
            return False, "Нельзя добавить самого себя"
        if not self.user_exists(friend_username):
            return False, "Пользователь не найден"

        user_a, user_b = sorted([username, friend_username])

        with self.lock:
            try:
                with self._connect() as conn:
                    existing = conn.execute(
                        "SELECT 1 FROM friendships WHERE user_a = ? AND user_b = ?",
                        (user_a, user_b),
                    ).fetchone()

                    if existing is not None:
                        return False, "Пользователь уже в друзьях"

                    conn.execute(
                        "INSERT INTO friendships (user_a, user_b) VALUES (?, ?)",
                        (user_a, user_b),
                    )
                    conn.commit()

                return True, "Пользователь добавлен в друзья"
            except Exception as e:
                return False, f"Ошибка базы данных: {e}"

    def delete_friend(self, username: str, friend_username: str) -> Tuple[bool, str]:
        username = username.strip()
        friend_username = friend_username.strip()

        if not friend_username:
            return False, "Укажи имя пользователя"
        if username == friend_username:
            return False, "Нельзя удалить самого себя"

        user_a, user_b = sorted([username, friend_username])

        with self.lock:
            try:
                with self._connect() as conn:
                    conn.execute(
                        "DELETE FROM friendships WHERE user_a = ? AND user_b = ?",
                        (user_a, user_b),
                    )
                    conn.execute(
                        """
                        DELETE FROM friend_requests
                        WHERE (sender = ? AND receiver = ?)
                           OR (sender = ? AND receiver = ?)
                        """,
                        (username, friend_username, friend_username, username),
                    )
                    conn.commit()
                return True, "Друг удалён"
            except Exception as e:
                return False, f"Ошибка базы данных: {e}"

    def list_friends(self, username: str) -> Tuple[bool, str, List[str]]:
        username = username.strip()

        try:
            with self._connect() as conn:
                rows = conn.execute(
                    """
                    SELECT
                        CASE
                            WHEN user_a = ? THEN user_b
                            ELSE user_a
                        END AS friend_name
                    FROM friendships
                    WHERE user_a = ? OR user_b = ?
                    ORDER BY friend_name
                    """,
                    (username, username, username),
                ).fetchall()

            friends = [row[0] for row in rows]
            return True, "Список друзей загружен", friends
        except Exception as e:
            return False, f"Ошибка базы данных: {e}", []

    def update_game_stats(self, username: str, won: bool) -> None:
        username = username.strip()
        today = date.today().isoformat()

        with self.lock:
            with self._connect() as conn:
                self._ensure_stats_row(conn, username)

                row = conn.execute(
                    "SELECT today_date FROM game_stats WHERE username = ?",
                    (username,),
                ).fetchone()

                if row is not None and row[0] != today:
                    conn.execute(
                        "UPDATE game_stats SET today_date = ?, today_wins = 0 WHERE username = ?",
                        (today, username),
                    )

                if won:
                    conn.execute(
                        """
                        UPDATE game_stats
                        SET total_games = total_games + 1,
                            wins = wins + 1,
                            today_wins = today_wins + 1
                        WHERE username = ?
                        """,
                        (username,),
                    )
                else:
                    conn.execute(
                        """
                        UPDATE game_stats
                        SET total_games = total_games + 1,
                            losses = losses + 1
                        WHERE username = ?
                        """,
                        (username,),
                    )

                conn.commit()

    def get_stats(self, username: str) -> Tuple[bool, str, Dict[str, int]]:
        username = username.strip()
        today = date.today().isoformat()

        try:
            with self._connect() as conn:
                self._ensure_stats_row(conn, username)

                row = conn.execute(
                    """
                    SELECT total_games, wins, losses, today_wins, today_date
                    FROM game_stats
                    WHERE username = ?
                    """,
                    (username,),
                ).fetchone()

                if row is None:
                    return False, "Статистика не найдена", {}

                total_games, wins, losses, today_wins, today_date = row

                if today_date != today:
                    today_wins = 0
                    conn.execute(
                        "UPDATE game_stats SET today_date = ?, today_wins = 0 WHERE username = ?",
                        (today, username),
                    )
                    conn.commit()

                stats = {
                    "total_games": total_games,
                    "wins": wins,
                    "losses": losses,
                    "today_wins": today_wins,
                }
                return True, "Статистика загружена", stats
        except Exception as e:
            return False, f"Ошибка базы данных: {e}", {}

    def get_friends_ranking(self, username: str) -> Tuple[bool, str, List[Dict[str, int]]]:
        username = username.strip()

        try:
            with self._connect() as conn:
                friend_rows = conn.execute(
                    """
                    SELECT
                        CASE
                            WHEN user_a = ? THEN user_b
                            ELSE user_a
                        END AS friend_name
                    FROM friendships
                    WHERE user_a = ? OR user_b = ?
                    """,
                    (username, username, username),
                ).fetchall()

                names = sorted(set([username] + [row[0] for row in friend_rows]))
                if not names:
                    return True, "Рейтинг загружен", []

                for name in names:
                    self._ensure_stats_row(conn, name)

                placeholders = ",".join("?" for _ in names)
                rows = conn.execute(
                    f"""
                    SELECT username, total_games, wins, losses, today_wins
                    FROM game_stats
                    WHERE username IN ({placeholders})
                    """,
                    names,
                ).fetchall()

                ranking = []
                for row in rows:
                    uname, total_games, wins, losses, today_wins = row
                    win_rate = round((wins / total_games) * 100, 1) if total_games else 0.0
                    ranking.append(
                        {
                            "username": uname,
                            "total_games": total_games,
                            "wins": wins,
                            "losses": losses,
                            "today_wins": today_wins,
                            "win_rate": win_rate,
                        }
                    )

                ranking.sort(
                    key=lambda x: (
                        -x["wins"],
                        -x["win_rate"],
                        -x["total_games"],
                        x["username"].lower(),
                    )
                )

                for i, item in enumerate(ranking, start=1):
                    item["rank"] = i

                return True, "Рейтинг загружен", ranking
        except Exception as e:
            return False, f"Ошибка базы данных: {e}", {}

    def create_friend_request(self, sender: str, receiver: str) -> Tuple[bool, str]:
        sender = sender.strip()
        receiver = receiver.strip()

        if not receiver:
            return False, "Укажи имя пользователя"
        if sender == receiver:
            return False, "Нельзя добавить самого себя"
        if not self.user_exists(receiver):
            return False, "Пользователь не найден"
        if self.are_friends(sender, receiver):
            return False, "Вы уже в друзьях"

        with self.lock:
            try:
                with self._connect() as conn:
                    pending_same = conn.execute(
                        """
                        SELECT 1 FROM friend_requests
                        WHERE sender = ? AND receiver = ? AND status = 'pending'
                        """,
                        (sender, receiver),
                    ).fetchone()

                    if pending_same is not None:
                        return False, f"Запрос уже отправлен пользователю {receiver}"

                    pending_reverse = conn.execute(
                        """
                        SELECT 1 FROM friend_requests
                        WHERE sender = ? AND receiver = ? AND status = 'pending'
                        """,
                        (receiver, sender),
                    ).fetchone()

                    if pending_reverse is not None:
                        return False, f"У вас уже есть входящий запрос от {receiver}"

                    conn.execute(
                        """
                        INSERT INTO friend_requests (sender, receiver, status)
                        VALUES (?, ?, 'pending')
                        """,
                        (sender, receiver),
                    )
                    conn.commit()

                return True, f"Запрос успешно отправлен пользователю {receiver}"
            except Exception as e:
                return False, f"Ошибка базы данных: {e}"

    def list_friend_requests(self, username: str) -> Tuple[bool, str, List[Dict[str, object]]]:
        username = username.strip()

        try:
            with self._connect() as conn:
                rows = conn.execute(
                    """
                    SELECT id, sender, receiver, status, created_at
                    FROM friend_requests
                    WHERE receiver = ? AND status = 'pending'
                    ORDER BY created_at DESC, id DESC
                    """,
                    (username,),
                ).fetchall()

            requests = [
                {
                    "id": row[0],
                    "sender": row[1],
                    "receiver": row[2],
                    "status": row[3],
                    "created_at": row[4],
                }
                for row in rows
            ]
            return True, "Запросы загружены", requests
        except Exception as e:
            return False, f"Ошибка базы данных: {e}", []

    def respond_friend_request(
        self,
        request_id: int,
        receiver: str,
        accept: bool,
    ) -> Tuple[bool, str, Optional[str]]:
        receiver = receiver.strip()

        with self.lock:
            try:
                with self._connect() as conn:
                    row = conn.execute(
                        """
                        SELECT sender, receiver, status
                        FROM friend_requests
                        WHERE id = ? AND receiver = ?
                        """,
                        (request_id, receiver),
                    ).fetchone()

                    if row is None:
                        return False, "Запрос не найден", None

                    sender, stored_receiver, status = row
                    if status != "pending":
                        return False, "Запрос уже обработан", None

                    if accept:
                        user_a, user_b = sorted([sender, stored_receiver])
                        conn.execute(
                            """
                            INSERT OR IGNORE INTO friendships (user_a, user_b)
                            VALUES (?, ?)
                            """,
                            (user_a, user_b),
                        )
                        conn.execute(
                            """
                            UPDATE friend_requests
                            SET status = 'accepted', responded_at = CURRENT_TIMESTAMP
                            WHERE id = ?
                            """,
                            (request_id,),
                        )
                        conn.commit()
                        return True, f"Пользователь {sender} добавлен в друзья", sender

                    conn.execute(
                        """
                        UPDATE friend_requests
                        SET status = 'rejected', responded_at = CURRENT_TIMESTAMP
                        WHERE id = ?
                        """,
                        (request_id,),
                    )
                    conn.commit()
                    return True, f"Запрос от {sender} отклонён", sender
            except Exception as e:
                return False, f"Ошибка базы данных: {e}", None

    def create_friend_challenge(
        self,
        sender: str,
        receiver: str,
        target_word: str,
    ) -> Tuple[bool, str, Optional[int]]:
        sender = sender.strip()
        receiver = receiver.strip()
        target_word = target_word.strip().upper()

        if sender == receiver:
            return False, "Нельзя загадать слово самому себе", None
        if not self.user_exists(receiver):
            return False, "Пользователь не найден", None
        if not self.are_friends(sender, receiver):
            return False, "Слово можно загадывать только другу", None
        if len(target_word) != 5 or not target_word.isalpha():
            return False, "Слово должно состоять из 5 букв", None

        with self.lock:
            try:
                with self._connect() as conn:
                    active = conn.execute(
                        """
                        SELECT 1 FROM friend_challenges
                        WHERE sender = ? AND receiver = ? AND finished = 0
                        """,
                        (sender, receiver),
                    ).fetchone()

                    if active is not None:
                        return False, "Уже есть активное слово этому другу", None

                    cur = conn.execute(
                        """
                        INSERT INTO friend_challenges
                        (sender, receiver, target_word, attempts_json, max_attempts, won, finished, surrendered)
                        VALUES (?, ?, ?, '[]', 6, 0, 0, 0)
                        """,
                        (sender, receiver, target_word),
                    )
                    conn.commit()
                    return True, "Слово загадано", cur.lastrowid
            except Exception as e:
                return False, f"Ошибка базы данных: {e}", None

    def get_friend_challenge(self, challenge_id: int, receiver: str) -> Optional[Dict[str, object]]:
        receiver = receiver.strip()

        try:
            with self._connect() as conn:
                row = conn.execute(
                    """
                    SELECT id, sender, receiver, target_word, attempts_json, max_attempts,
                           won, finished, surrendered, created_at, solved_at, solved_attempts
                    FROM friend_challenges
                    WHERE id = ? AND receiver = ?
                    """,
                    (challenge_id, receiver),
                ).fetchone()

            if row is None:
                return None

            attempts = json.loads(row[4] or "[]")
            return {
                "id": row[0],
                "sender": row[1],
                "receiver": row[2],
                "target_word": row[3],
                "attempts": attempts,
                "max_attempts": row[5],
                "won": bool(row[6]),
                "finished": bool(row[7]),
                "surrendered": bool(row[8]),
                "created_at": row[9],
                "solved_at": row[10],
                "solved_attempts": row[11],
            }
        except Exception:
            return None

    def save_friend_challenge_state(
        self,
        challenge_id: int,
        receiver: str,
        attempts: List[Dict[str, object]],
        won: bool,
        finished: bool,
        surrendered: bool = False,
        solved_attempts: Optional[int] = None,
    ) -> None:
        receiver = receiver.strip()

        with self.lock:
            with self._connect() as conn:
                conn.execute(
                    """
                    UPDATE friend_challenges
                    SET attempts_json = ?,
                        won = ?,
                        finished = ?,
                        surrendered = ?,
                        solved_at = CASE WHEN ? = 1 THEN CURRENT_TIMESTAMP ELSE solved_at END,
                        solved_attempts = ?
                    WHERE id = ? AND receiver = ?
                    """,
                    (
                        json.dumps(attempts, ensure_ascii=False),
                        1 if won else 0,
                        1 if finished else 0,
                        1 if surrendered else 0,
                        1 if finished and won else 0,
                        solved_attempts,
                        challenge_id,
                        receiver,
                    ),
                )
                conn.commit()

    def list_friend_challenges(self, username: str) -> Tuple[bool, str, List[Dict[str, object]]]:
        username = username.strip()

        try:
            with self._connect() as conn:
                rows = conn.execute(
                    """
                    SELECT id, sender, receiver, target_word, attempts_json, max_attempts,
                           won, finished, surrendered, created_at, solved_at, solved_attempts
                    FROM friend_challenges
                    WHERE receiver = ?
                    ORDER BY created_at DESC, id DESC
                    """,
                    (username,),
                ).fetchall()

            challenges: List[Dict[str, object]] = []
            for row in rows:
                sender = row[1]
                if not self.are_friends(sender, username):
                    continue

                attempts = json.loads(row[4] or "[]")
                won = bool(row[6])
                finished = bool(row[7])
                target_word = row[3]

                if finished:
                    display_word = target_word
                    if won:
                        solved_attempts = row[11] or len(attempts)
                        status_text = f"отгадано с {solved_attempts} попытки"
                    else:
                        status_text = "не отгадано"
                else:
                    display_word = "XXXXX"
                    status_text = "ожидает ответа"

                challenges.append(
                    {
                        "id": row[0],
                        "sender": sender,
                        "receiver": row[2],
                        "display_word": display_word,
                        "finished": finished,
                        "won": won,
                        "attempts": attempts,
                        "attempts_used": len(attempts),
                        "max_attempts": row[5],
                        "surrendered": bool(row[8]),
                        "created_at": row[9],
                        "solved_at": row[10],
                        "solved_attempts": row[11],
                        "status_text": status_text,
                    }
                )

            return True, "Слова друзей загружены", challenges
        except Exception as e:
            return False, f"Ошибка базы данных: {e}", {}