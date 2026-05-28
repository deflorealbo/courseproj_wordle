import random
import threading
import time
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple, Any

from common.utils import get_resource_dir
from server.database import UserDatabase


@dataclass
class DuelInvite:
    id: int
    sender: str
    receiver: str
    target_word: str
    created_at: float
    expires_at: float
    status: str = "pending"  # pending / accepted / rejected / expired
    responded_at: Optional[float] = None
    response_by: Optional[str] = None


@dataclass
class DuelSession:
    id: int
    invite_id: int
    sender: str
    receiver: str
    target_word: str
    current_turn: str
    attempts_by_user: Dict[str, int] = field(default_factory=dict)
    max_attempts_per_user: int = 3
    history: List[Dict[str, Any]] = field(default_factory=list)
    finished: bool = False
    winner: Optional[str] = None
    loser: Optional[str] = None
    created_at: float = field(default_factory=time.time)

    def other(self, username: str) -> str:
        return self.receiver if username == self.sender else self.sender


class FriendChallengeManager:
    def __init__(self, database: Optional[UserDatabase] = None, word_list: Optional[List[str]] = None):
        self.db = database or UserDatabase()
        if word_list is None:
            word_list = self._load_words_from_file()
        self.word_list = [w.upper().strip() for w in word_list if len(w.strip()) == 5 and w.strip().isalpha()]
        if not self.word_list:
            raise RuntimeError("В words.txt нет подходящих слов из 5 букв")

        self._lock = threading.RLock()
        self._invite_seq = 1
        self._duel_seq = 1
        self._invites: Dict[int, DuelInvite] = {}
        self._duels: Dict[int, DuelSession] = {}

    def _load_words_from_file(self) -> List[str]:
        words_path = get_resource_dir() / "data" / "words.txt"
        with open(words_path, "r", encoding="utf-8") as f:
            return [line.strip().upper() for line in f if line.strip()]

    @staticmethod
    def _evaluate_guess(target_word: str, guess_word: str) -> List[dict]:
        target_chars = list(target_word)
        guess_chars = list(guess_word)
        statuses = ["absent"] * len(target_chars)
        remaining: Dict[str, int] = {}
        for i in range(len(target_chars)):
            if guess_chars[i] == target_chars[i]:
                statuses[i] = "correct"
            else:
                letter = target_chars[i]
                remaining[letter] = remaining.get(letter, 0) + 1
        for i in range(len(guess_chars)):
            if statuses[i] == "correct":
                continue
            letter = guess_chars[i]
            if remaining.get(letter, 0) > 0:
                statuses[i] = "present"
                remaining[letter] -= 1
        return [{"letter": guess_chars[i], "status": statuses[i]} for i in range(len(guess_chars))]

    # --- old friend-word feature (kept for compatibility) ---
    def create_challenge(self, sender: str, receiver: str, target_word: str) -> Tuple[bool, str, Optional[int]]:
        return self.db.create_friend_challenge(sender, receiver, target_word)

    def list_challenges(self, username: str):
        return self.db.list_friend_challenges(username)

    def guess(self, receiver: str, challenge_id: int, guess_word: str) -> Tuple[bool, str, Optional[dict]]:
        session = self.db.get_friend_challenge(challenge_id, receiver)
        if session is None:
            return False, "Слово не найдено", None
        if session["finished"]:
            return False, "Это слово уже закрыто", None
        guess = guess_word.strip().upper()
        if len(guess) != 5:
            return False, "Слово должно быть длиной 5 букв", None
        if not guess.isalpha():
            return False, "Используй только буквы", None
        target_word = session["target_word"].upper()
        if guess == target_word:
            feedback = self._evaluate_guess(target_word, guess)
            attempts = list(session["attempts"])
            attempts.append({"guess": guess, "feedback": feedback})
            self.db.save_friend_challenge_state(
                challenge_id=challenge_id,
                receiver=receiver,
                attempts=attempts,
                won=True,
                finished=True,
                surrendered=False,
                solved_attempts=len(attempts),
            )
            self.db.update_game_stats(receiver, True)
            ok, _, stats = self.db.get_stats(receiver)
            result = {
                "challenge_id": challenge_id,
                "outcome": "win",
                "guess": guess,
                "feedback": feedback,
                "won": True,
                "finished": True,
                "surrendered": False,
                "target_word": target_word,
                "attempts_used": len(attempts),
                "attempts_left": max(0, session["max_attempts"] - len(attempts)),
                "max_attempts": session["max_attempts"],
                "stats": stats if ok else {},
                "sender": session["sender"],
                "receiver": receiver,
            }
            return True, "Слово угадано", result
        if guess not in self.word_list:
            return False, "Такого слова нет в словаре", None
        feedback = self._evaluate_guess(target_word, guess)
        attempts = list(session["attempts"])
        attempts.append({"guess": guess, "feedback": feedback})
        outcome = "continue"
        finished = False
        won = False
        message = "Попытка принята"
        if len(attempts) >= session["max_attempts"]:
            outcome = "loss"
            finished = True
            message = f"Попытки закончились. Загаданное слово: {target_word}"
        self.db.save_friend_challenge_state(
            challenge_id=challenge_id,
            receiver=receiver,
            attempts=attempts,
            won=won,
            finished=finished,
            surrendered=False,
            solved_attempts=None,
        )
        if finished:
            self.db.update_game_stats(receiver, False)
        ok, _, stats = self.db.get_stats(receiver)
        result = {
            "challenge_id": challenge_id,
            "outcome": outcome,
            "guess": guess,
            "feedback": feedback,
            "won": won,
            "finished": finished,
            "surrendered": False,
            "target_word": target_word,
            "attempts_used": len(attempts),
            "attempts_left": max(0, session["max_attempts"] - len(attempts)),
            "max_attempts": session["max_attempts"],
            "stats": stats if ok else {},
            "sender": session["sender"],
            "receiver": receiver,
        }
        return True, message, result

    def surrender(self, receiver: str, challenge_id: int) -> Tuple[bool, str, Optional[dict]]:
        session = self.db.get_friend_challenge(challenge_id, receiver)
        if session is None:
            return False, "Слово не найдено", None
        if session["finished"]:
            return False, "Это слово уже закрыто", None
        self.db.save_friend_challenge_state(
            challenge_id=challenge_id,
            receiver=receiver,
            attempts=list(session["attempts"]),
            won=False,
            finished=True,
            surrendered=True,
            solved_attempts=None,
        )
        self.db.update_game_stats(receiver, False)
        ok, _, stats = self.db.get_stats(receiver)
        result = {
            "challenge_id": challenge_id,
            "outcome": "surrender",
            "guess": None,
            "feedback": [],
            "won": False,
            "finished": True,
            "surrendered": True,
            "target_word": session["target_word"],
            "attempts_used": len(session["attempts"]),
            "attempts_left": max(0, session["max_attempts"] - len(session["attempts"])),
            "max_attempts": session["max_attempts"],
            "stats": stats if ok else {},
            "sender": session["sender"],
            "receiver": receiver,
        }
        return True, "Игра завершена досрочно", result

    # --- new synced 2-player duel feature ---
    def create_duel_invite(self, sender: str, receiver: str) -> Tuple[bool, str, Optional[dict]]:
        sender = sender.strip()
        receiver = receiver.strip()
        if not sender or not receiver:
            return False, "Укажи имя друга", None
        if sender == receiver:
            return False, "Нельзя пригласить самого себя", None
        if not self.db.user_exists(receiver):
            return False, "Пользователь не найден", None
        if not self.db.are_friends(sender, receiver):
            return False, "Играть можно только с другом", None
        with self._lock:
            for invite in self._invites.values():
                if invite.status == "pending" and {invite.sender, invite.receiver} == {sender, receiver}:
                    return False, "Уже есть активное приглашение", None
            invite_id = self._invite_seq
            self._invite_seq += 1
            target_word = random.choice(self.word_list)
            now = time.time()
            invite = DuelInvite(
                id=invite_id,
                sender=sender,
                receiver=receiver,
                target_word=target_word,
                created_at=now,
                expires_at=now + 60.0,
            )
            self._invites[invite_id] = invite
        return True, "Приглашение отправлено", self._invite_to_payload(invite)

    def respond_duel_invite(self, invite_id: int, receiver: str, accept: bool) -> Tuple[bool, str, Optional[dict]]:
        receiver = receiver.strip()
        with self._lock:
            invite = self._invites.get(invite_id)
            if invite is None:
                return False, "Приглашение не найдено", None
            if invite.receiver != receiver:
                return False, "Это приглашение не для тебя", None
            if invite.status != "pending":
                return False, "Приглашение уже обработано", None
            invite.status = "accepted" if accept else "rejected"
            invite.responded_at = time.time()
            invite.response_by = receiver
            payload = self._invite_to_payload(invite)
            if not accept:
                return True, "Приглашение отклонено", payload
            duel = self._create_duel_from_invite(invite)
        payload = self._duel_to_payload(duel)
        return True, "Приглашение принято", payload

    def expire_pending_invites(self) -> List[dict]:
        expired: List[dict] = []
        now = time.time()
        with self._lock:
            for invite in self._invites.values():
                if invite.status == "pending" and invite.expires_at <= now:
                    invite.status = "expired"
                    invite.responded_at = now
                    invite.response_by = None
                    expired.append(self._invite_to_payload(invite))
        return expired

    def get_invite(self, invite_id: int) -> Optional[dict]:
        with self._lock:
            invite = self._invites.get(invite_id)
            if not invite:
                return None
            return self._invite_to_payload(invite)

    def get_duel(self, duel_id: int) -> Optional[dict]:
        with self._lock:
            duel = self._duels.get(duel_id)
            if not duel:
                return None
            return self._duel_to_payload(duel)

    def guess_duel(self, duel_id: int, username: str, guess_word: str) -> Tuple[bool, str, Optional[dict]]:
        username = username.strip()
        guess = guess_word.strip().upper()
        with self._lock:
            duel = self._duels.get(duel_id)
            if duel is None:
                return False, "Дуэль не найдена", None
            if duel.finished:
                return False, "Дуэль уже завершена", None
            if username not in (duel.sender, duel.receiver):
                return False, "Ты не участник этой дуэли", None
            if username != duel.current_turn:
                return False, "Сейчас не твой ход", None
            if len(guess) != 5:
                return False, "Слово должно быть длиной 5 букв", None
            if not guess.isalpha():
                return False, "Используй только буквы", None
            if guess not in self.word_list:
                return False, "Такого слова нет в словаре", None

            feedback = self._evaluate_guess(duel.target_word, guess)
            duel.attempts_by_user[username] = duel.attempts_by_user.get(username, 0) + 1
            duel.history.append({
                "username": username,
                "guess": guess,
                "feedback": feedback,
                "attempt_no": len(duel.history) + 1,
            })

            if guess == duel.target_word:
                duel.finished = True
                duel.winner = username
                duel.loser = duel.other(username)
                result = self._duel_to_payload(duel)
                result.update({
                    "outcome": "win",
                    "guess": guess,
                    "feedback": feedback,
                    "message": "Слово угадано",
                })
                return True, "Слово угадано", result

            # move turn to the other player if they still have attempts left
            other = duel.other(username)
            if duel.attempts_by_user.get(other, 0) < duel.max_attempts_per_user:
                duel.current_turn = other
            elif duel.attempts_by_user.get(username, 0) < duel.max_attempts_per_user:
                duel.current_turn = username
            else:
                duel.finished = True
                duel.winner = None
                duel.loser = None

            # if both exhausted, end without winner
            if duel.attempts_by_user.get(duel.sender, 0) >= duel.max_attempts_per_user and duel.attempts_by_user.get(duel.receiver, 0) >= duel.max_attempts_per_user:
                duel.finished = True

            result = self._duel_to_payload(duel)
            result.update({
                "outcome": "continue" if not duel.finished else "loss",
                "guess": guess,
                "feedback": feedback,
                "message": "Попытка принята" if not duel.finished else f"Попытки закончились. Загаданное слово: {duel.target_word}",
            })
            return True, result["message"], result

    def surrender_duel(self, duel_id: int, username: str) -> Tuple[bool, str, Optional[dict]]:
        username = username.strip()
        with self._lock:
            duel = self._duels.get(duel_id)
            if duel is None:
                return False, "Дуэль не найдена", None
            if duel.finished:
                return False, "Дуэль уже завершена", None
            if username not in (duel.sender, duel.receiver):
                return False, "Ты не участник этой дуэли", None
            duel.finished = True
            duel.winner = duel.other(username)
            duel.loser = username
            result = self._duel_to_payload(duel)
            result.update({"outcome": "surrender", "message": "Игрок сдался"})
            return True, "Игрок сдался", result

    def _create_duel_from_invite(self, invite: DuelInvite) -> DuelSession:
        duel_id = self._duel_seq
        self._duel_seq += 1
        duel = DuelSession(
            id=duel_id,
            invite_id=invite.id,
            sender=invite.sender,
            receiver=invite.receiver,
            target_word=invite.target_word,
            current_turn=invite.sender,
            attempts_by_user={invite.sender: 0, invite.receiver: 0},
        )
        self._duels[duel_id] = duel
        return duel

    def _invite_to_payload(self, invite: DuelInvite) -> dict:
        return {
            "invite_id": invite.id,
            "sender": invite.sender,
            "receiver": invite.receiver,
            "status": invite.status,
            "created_at": invite.created_at,
            "expires_at": invite.expires_at,
            "expires_in": max(0, int(round(invite.expires_at - time.time()))) if invite.status == "pending" else 0,
            "target_word_length": len(invite.target_word),
        }

    def _duel_to_payload(self, duel: DuelSession) -> dict:
        return {
            "duel_id": duel.id,
            "invite_id": duel.invite_id,
            "sender": duel.sender,
            "receiver": duel.receiver,
            "opponent": duel.receiver,
            "target_word_length": len(duel.target_word),
            "current_turn": duel.current_turn,
            "attempts_by_user": dict(duel.attempts_by_user),
            "history": list(duel.history),
            "max_attempts": duel.max_attempts_per_user,
            "finished": duel.finished,
            "winner": duel.winner,
            "loser": duel.loser,
            "word_length": len(duel.target_word),
            "attempts_total": len(duel.history),
            "your_turn": False,
        }
