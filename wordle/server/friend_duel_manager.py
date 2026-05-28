import random
import threading
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Tuple

from common import protocol as proto

CMD_DUEL_INVITE = proto.CMD_DUEL_INVITE
CMD_DUEL_INVITE_RESULT = getattr(
    proto,
    "CMD_DUEL_INVITE_RESULT",
    getattr(proto, "CMD_DUEL_INVITE_REJECTED", "DUEL_INVITE_RESULT"),
)
CMD_DUEL_STARTED = getattr(proto, "CMD_DUEL_STARTED", getattr(proto, "CMD_DUEL_START", "DUEL_STARTED"))
CMD_DUEL_START = CMD_DUEL_STARTED  # compatibility alias
CMD_DUEL_STATE = proto.CMD_DUEL_STATE
CMD_DUEL_FINISHED = getattr(proto, "CMD_DUEL_FINISHED", "DUEL_FINISHED")
RESP_ERROR = proto.RESP_ERROR
RESP_OK = proto.RESP_OK


@dataclass
class DuelInvite:
    invite_id: int
    sender: str
    receiver: str
    timer: threading.Timer
    created_at: float
    status: str = "pending"
    reason: str = ""


@dataclass
class DuelSession:
    duel_id: int
    sender: str
    receiver: str
    target_word: str
    current_turn: str
    attempts: List[Dict[str, Any]] = field(default_factory=list)
    finished: bool = False
    winner: Optional[str] = None
    loser: Optional[str] = None
    surrendered_by: Optional[str] = None
    max_attempts_per_player: int = 3
    created_at: float = 0.0


class DuelManager:
    def __init__(
        self,
        database,
        word_list: List[str],
        push_packet: Callable[..., bool],
        is_online: Callable[[str], bool],
    ) -> None:
        self.db = database
        self.word_list = [
            w.upper().strip()
            for w in word_list
            if isinstance(w, str) and len(w.strip()) == 5 and w.strip().isalpha()
        ]
        if not self.word_list:
            raise RuntimeError("В списке слов нет подходящих слов из 5 букв")

        self.push_packet = push_packet
        self.is_online = is_online

        self.lock = threading.Lock()
        self._invite_seq = 1
        self._duel_seq = 1

        self.invites: Dict[int, DuelInvite] = {}
        self.sessions: Dict[int, DuelSession] = {}
        self.user_to_duel: Dict[str, int] = {}

    @staticmethod
    def _now() -> float:
        return time.time()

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

    def _get_user_stats(self, username: str) -> Dict[str, Any]:
        try:
            ok, _, stats = self.db.get_stats(username)
            if ok and isinstance(stats, dict):
                return stats
        except Exception:
            pass
        return {}

    def _attempts_by_player(self, session: DuelSession) -> Dict[str, int]:
        attempts_by_player = {session.sender: 0, session.receiver: 0}
        for attempt in session.attempts:
            player = attempt.get("player")
            if player in attempts_by_player:
                attempts_by_player[player] += 1
        return attempts_by_player

    def _build_state(self, session: DuelSession, message: str = "") -> Dict[str, Any]:
        total_used = len(session.attempts)
        total_max = session.max_attempts_per_player * 2
        last_attempt = session.attempts[-1] if session.attempts else None
        attempts_by_player = self._attempts_by_player(session)

        state = {
            "duel_id": session.duel_id,
            "players": [session.sender, session.receiver],
            "sender": session.sender,
            "receiver": session.receiver,
            "opponent": session.receiver,
            "target_word_length": len(session.target_word),
            "word_length": len(session.target_word),
            "target_word": session.target_word if session.finished else None,
            "revealed_word": session.target_word if session.finished else None,
            "attempts": session.attempts,
            "history": session.attempts,
            "attempts_by_player": attempts_by_player,
            "attempts_by_user": attempts_by_player,
            "attempts_used": total_used,
            "attempts_total": total_used,
            "attempts_left": max(0, total_max - total_used),
            "max_attempts_total": total_max,
            "max_attempts_per_player": session.max_attempts_per_player,
            "current_turn": session.current_turn,
            "turn_username": session.current_turn,
            "next_turn": session.current_turn,
            "finished": session.finished,
            "winner": session.winner,
            "loser": session.loser,
            "surrendered_by": session.surrendered_by,
            "message": message,
            "status_text": message,
            "your_turn": False,
            "outcome": "finished" if session.finished else "continue",
        }

        if last_attempt:
            state["guess"] = last_attempt.get("guess")
            state["feedback"] = last_attempt.get("feedback", [])
            state["attempt_no"] = len(session.attempts)

        return state

    def _build_packet(
        self,
        session: DuelSession,
        *,
        command: str,
        message: str = "",
        stats: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        state = self._build_state(session, message=message)
        last_attempt = session.attempts[-1] if session.attempts else None

        return {
            "command": command,
            "status": RESP_OK,
            "message": message,
            "state": state,
            "duel_state": state,
            "result": {
                "duel_state": state,
                "state": state,
                "guess": last_attempt.get("guess") if last_attempt else None,
                "feedback": last_attempt.get("feedback") if last_attempt else [],
                "turn_username": state.get("turn_username"),
                "current_turn": state.get("current_turn"),
                "next_turn": state.get("next_turn"),
                "finished": state.get("finished", False),
                "winner": state.get("winner"),
                "loser": state.get("loser"),
                "target_word": state.get("target_word"),
                "attempts": state.get("attempts"),
                "attempts_used": state.get("attempts_used"),
                "attempts_left": state.get("attempts_left"),
                "max_attempts_total": state.get("max_attempts_total"),
                "max_attempts_per_player": state.get("max_attempts_per_player"),
                "message": message,
            },
            "duel_id": state.get("duel_id"),
            "players": state.get("players"),
            "sender": state.get("sender"),
            "receiver": state.get("receiver"),
            "opponent": state.get("opponent"),
            "attempts": state.get("attempts"),
            "history": state.get("history"),
            "attempts_by_player": state.get("attempts_by_player"),
            "attempts_by_user": state.get("attempts_by_user"),
            "attempts_used": state.get("attempts_used"),
            "attempts_total": state.get("attempts_total"),
            "attempts_left": state.get("attempts_left"),
            "max_attempts_total": state.get("max_attempts_total"),
            "max_attempts_per_player": state.get("max_attempts_per_player"),
            "current_turn": state.get("current_turn"),
            "turn_username": state.get("turn_username"),
            "next_turn": state.get("next_turn"),
            "finished": state.get("finished"),
            "winner": state.get("winner"),
            "loser": state.get("loser"),
            "surrendered_by": state.get("surrendered_by"),
            "target_word_length": state.get("target_word_length"),
            "word_length": state.get("word_length"),
            "target_word": state.get("target_word"),
            "revealed_word": state.get("revealed_word"),
            "stats": stats or {},
        }

    def _push_to_user(
        self,
        username: str,
        *,
        command: str,
        session: DuelSession,
        message: str = "",
        stats: Optional[Dict[str, Any]] = None,
    ) -> bool:
        if not self.is_online(username):
            return False

        payload = self._build_packet(session, command=command, message=message, stats=stats)

        # _send_push() in WordleServer already receives `command` separately,
        # so we must remove it from the payload to avoid conflicts.
        payload = dict(payload)
        payload.pop("command", None)

        return bool(self.push_packet(username, command, **payload))

    def _push_state_to_both(self, session: DuelSession, message: str = "") -> None:
        for username in (session.sender, session.receiver):
            self._push_to_user(
                username,
                command=CMD_DUEL_STATE if not session.finished else CMD_DUEL_FINISHED,
                session=session,
                message=message,
                stats=self._get_user_stats(username) if session.finished else {},
            )

    def _cleanup_session(self, duel_id: int) -> None:
        session = self.sessions.pop(duel_id, None)
        if session is None:
            return
        self.user_to_duel.pop(session.sender, None)
        self.user_to_duel.pop(session.receiver, None)

    def _is_busy(self, username: str) -> bool:
        if username in self.user_to_duel:
            return True
        for invite in self.invites.values():
            if invite.status == "pending" and (invite.sender == username or invite.receiver == username):
                return True
        return False

    def expire_pending_invites(self) -> List[Dict[str, Any]]:
        expired: List[Dict[str, Any]] = []
        now = self._now()

        with self.lock:
            for invite_id, invite in list(self.invites.items()):
                if invite.status != "pending":
                    continue
                if now - invite.created_at < 60.0:
                    continue

                invite.status = "expired"
                self.invites.pop(invite_id, None)
                try:
                    invite.timer.cancel()
                except Exception:
                    pass

                expired.append(
                    {
                        "invite_id": invite.invite_id,
                        "sender": invite.sender,
                        "receiver": invite.receiver,
                        "created_at": invite.created_at,
                        "reason": "timeout",
                    }
                )

        return expired

    def create_duel_invite(self, sender: str, receiver: str) -> Tuple[bool, str, Optional[int]]:
        sender = sender.strip()
        receiver = receiver.strip()

        if not sender or not receiver:
            return False, "Укажи имя пользователя", None
        if sender == receiver:
            return False, "Нельзя пригласить самого себя", None
        if not self.db.are_friends(sender, receiver):
            return False, "Приглашать можно только друга", None
        if not self.is_online(receiver):
            return False, "Пользователь сейчас не в сети", None

        with self.lock:
            if self._is_busy(sender):
                return False, "Ты уже участвуешь в приглашении или дуэли", None
            if self._is_busy(receiver):
                return False, "У друга уже есть активное приглашение или дуэль", None

            invite_id = self._invite_seq
            self._invite_seq += 1

            timer = threading.Timer(60.0, self._expire_invite, args=(invite_id,))
            timer.daemon = True
            invite = DuelInvite(
                invite_id=invite_id,
                sender=sender,
                receiver=receiver,
                timer=timer,
                created_at=self._now(),
            )
            self.invites[invite_id] = invite
            timer.start()

        return True, "Приглашение отправлено", invite_id

    def _expire_invite(self, invite_id: int) -> None:
        with self.lock:
            invite = self.invites.get(invite_id)
            if invite is None or invite.status != "pending":
                return

            invite.status = "expired"
            sender = invite.sender
            receiver = invite.receiver
            self.invites.pop(invite_id, None)

        if self.is_online(sender):
            self.push_packet(
                sender,
                CMD_DUEL_INVITE_RESULT,
                status=RESP_ERROR,
                message=f"{receiver} не ответил на приглашение за 1 минуту. Попробуй пригласить другого друга.",
                invite_id=invite_id,
                friend_username=receiver,
                reason="timeout",
            )

    def get_invite(self, invite_id: int) -> Optional[Dict[str, Any]]:
        with self.lock:
            invite = self.invites.get(invite_id)
            if invite is None:
                return None
            return {
                "invite_id": invite.invite_id,
                "sender": invite.sender,
                "receiver": invite.receiver,
                "status": invite.status,
                "created_at": invite.created_at,
                "reason": invite.reason,
            }

    def respond_duel_invite(
        self,
        invite_id: int,
        receiver: str,
        accept: bool,
        reason: str = "",
    ) -> Tuple[bool, str, Optional[Dict[str, Any]]]:
        receiver = receiver.strip()

        with self.lock:
            invite = self.invites.get(invite_id)
            if invite is None:
                return False, "Приглашение не найдено", None
            if invite.receiver != receiver:
                return False, "Это приглашение не адресовано тебе", None
            if invite.status != "pending":
                return False, "Приглашение уже обработано", None

            try:
                invite.timer.cancel()
            except Exception:
                pass

            self.invites.pop(invite_id, None)
            sender = invite.sender

            if not accept:
                if self.is_online(sender):
                    self.push_packet(
                        sender,
                        CMD_DUEL_INVITE_RESULT,
                        status=RESP_ERROR,
                        message="Друг отказался присоединиться",
                        invite_id=invite_id,
                        sender=sender,
                        receiver=receiver,
                        reason=reason or "declined",
                    )
                return True, "Приглашение отклонено", {
                    "invite_id": invite_id,
                    "sender": sender,
                    "receiver": receiver,
                    "accepted": False,
                    "reason": reason or "declined",
                }

            if not self.is_online(sender):
                return False, "Друг уже не в сети", None
            if self._is_busy(sender) or self._is_busy(receiver):
                return False, "Один из игроков уже занят", None

            duel_id = self._duel_seq
            self._duel_seq += 1

            target_word = random.choice(self.word_list)
            session = DuelSession(
                duel_id=duel_id,
                sender=sender,
                receiver=receiver,
                target_word=target_word,
                current_turn=sender,
                created_at=self._now(),
            )
            self.sessions[duel_id] = session
            self.user_to_duel[sender] = duel_id
            self.user_to_duel[receiver] = duel_id

        start_message = "Дуэль началась"
        for username in (sender, receiver):
            self._push_to_user(
                username,
                command=CMD_DUEL_STARTED,
                session=session,
                message=start_message,
                stats={},
            )

        return True, "Приглашение принято", {
            "invite_id": invite_id,
            "sender": sender,
            "receiver": receiver,
            "accepted": True,
            "duel_id": duel_id,
            "state": self._build_state(session, message=start_message),
        }

    def get_duel(self, duel_id: int) -> Optional[Dict[str, Any]]:
        with self.lock:
            session = self.sessions.get(duel_id)
            if session is None:
                return None
            return self._build_state(session)

    def get_state_for_user(self, username: str, duel_id: int) -> Optional[Dict[str, Any]]:
        with self.lock:
            session = self.sessions.get(duel_id)
            if session is None:
                return None
            if username not in (session.sender, session.receiver):
                return None
            return self._build_state(session)

    def guess_duel(
        self,
        duel_id: int,
        username: str,
        guess_word: str,
    ) -> Tuple[bool, str, Optional[Dict[str, Any]]]:
        username = username.strip()
        guess = guess_word.strip().upper()

        with self.lock:
            session = self.sessions.get(duel_id)
            if session is None:
                return False, "Дуэль не найдена", None
            if session.finished:
                return False, "Дуэль уже завершена", None
            if username not in (session.sender, session.receiver):
                return False, "Ты не участник этой дуэли", None
            if username != session.current_turn:
                return False, "Сейчас не твоя очередь", None
            if len(guess) != len(session.target_word):
                return False, f"Слово должно быть длиной {len(session.target_word)} букв", None
            if not guess.isalpha():
                return False, "Используй только буквы", None
            if guess not in self.word_list:
                return False, "Такого слова нет в словаре", None

            feedback = self._evaluate_guess(session.target_word, guess)
            session.attempts.append(
                {
                    "player": username,
                    "guess": guess,
                    "feedback": feedback,
                }
            )

            opponent = session.receiver if username == session.sender else session.sender
            total_max = session.max_attempts_per_player * 2

            if guess == session.target_word:
                session.finished = True
                session.winner = username
                session.loser = opponent
                session.surrendered_by = None
                session.current_turn = username

                self.db.update_game_stats(username, True)
                self.db.update_game_stats(opponent, False)

                message = f"{username} победил. Слово: {session.target_word}"
                actor_stats = self._get_user_stats(username)
                state = self._build_state(session, message=message)
                result = {
                    "outcome": "win",
                    "guess": guess,
                    "feedback": feedback,
                    "won": True,
                    "finished": True,
                    "target_word": session.target_word,
                    "winner": username,
                    "loser": opponent,
                    "message": message,
                    "stats": actor_stats,
                    "state": state,
                    "duel_state": state,
                    "turn_username": session.current_turn,
                    "current_turn": session.current_turn,
                    "attempts": session.attempts,
                }

                self._push_state_to_both(session, message=message)
                self._cleanup_session(duel_id)
                return True, "Попытка принята", result

            current_total_turns = len(session.attempts)
            if current_total_turns >= total_max:
                session.finished = True
                session.winner = None
                session.loser = None
                session.surrendered_by = None

                self.db.update_game_stats(session.sender, False)
                self.db.update_game_stats(session.receiver, False)

                message = f"Попытки закончились. Победителя нет. Слово: {session.target_word}"
                actor_stats = self._get_user_stats(username)
                state = self._build_state(session, message=message)
                result = {
                    "outcome": "draw",
                    "guess": guess,
                    "feedback": feedback,
                    "won": False,
                    "finished": True,
                    "target_word": session.target_word,
                    "winner": None,
                    "loser": None,
                    "message": message,
                    "stats": actor_stats,
                    "state": state,
                    "duel_state": state,
                    "turn_username": session.current_turn,
                    "current_turn": session.current_turn,
                    "attempts": session.attempts,
                }

                self._push_state_to_both(session, message=message)
                self._cleanup_session(duel_id)
                return True, "Попытка принята", result

            session.current_turn = opponent
            remaining_turns = total_max - current_total_turns
            message = f"Ход переходит к {opponent}"

            actor_stats = self._get_user_stats(username)
            state = self._build_state(session, message=message)
            result = {
                "outcome": "continue",
                "guess": guess,
                "feedback": feedback,
                "won": False,
                "finished": False,
                "target_word": None,
                "winner": None,
                "loser": None,
                "message": message,
                "stats": actor_stats,
                "state": state,
                "duel_state": state,
                "turn_username": session.current_turn,
                "current_turn": session.current_turn,
                "attempts": session.attempts,
                "attempts_left": remaining_turns,
            }

        self._push_state_to_both(session, message=message)
        return True, "Попытка принята", result

    def surrender_duel(
        self,
        duel_id: int,
        username: str,
    ) -> Tuple[bool, str, Optional[Dict[str, Any]]]:
        username = username.strip()

        with self.lock:
            session = self.sessions.get(duel_id)
            if session is None:
                return False, "Дуэль не найдена", None
            if session.finished:
                return False, "Дуэль уже завершена", None
            if username not in (session.sender, session.receiver):
                return False, "Ты не участник этой дуэли", None

            opponent = session.receiver if username == session.sender else session.sender
            session.current_turn = username
            session.finished = True
            session.winner = opponent
            session.loser = username
            session.surrendered_by = username

            self.db.update_game_stats(username, False)
            self.db.update_game_stats(opponent, True)

            message = f"{username} сдался. Победа присуждена {opponent}."
            actor_stats = self._get_user_stats(username)
            state = self._build_state(session, message=message)
            result = {
                "outcome": "surrender",
                "guess": None,
                "feedback": [],
                "won": False,
                "finished": True,
                "target_word": session.target_word,
                "winner": opponent,
                "loser": username,
                "message": message,
                "stats": actor_stats,
                "state": state,
                "duel_state": state,
                "turn_username": session.current_turn,
                "current_turn": session.current_turn,
                "attempts": session.attempts,
            }

        self._push_state_to_both(session, message=message)
        self._cleanup_session(duel_id)
        return True, "Дуэль завершена", result

    def handle_disconnect(self, username: str) -> None:
        username = username.strip()
        duel_id = self.user_to_duel.get(username)

        if duel_id is None:
            with self.lock:
                for invite_id, invite in list(self.invites.items()):
                    if invite.sender == username or invite.receiver == username:
                        try:
                            invite.timer.cancel()
                        except Exception:
                            pass
                        self.invites.pop(invite_id, None)
                        other = invite.receiver if invite.sender == username else invite.sender
                        if self.is_online(other):
                            self.push_packet(
                                other,
                                CMD_DUEL_INVITE_RESULT,
                                status=RESP_ERROR,
                                message=f"{username} вышел из сети. Приглашение отменено.",
                                invite_id=invite_id,
                                friend_username=other,
                                reason="disconnect",
                            )
            return

        with self.lock:
            session = self.sessions.get(duel_id)
            if session is None or session.finished:
                self.user_to_duel.pop(username, None)
                return

            opponent = session.receiver if username == session.sender else session.sender
            session.current_turn = username
            session.finished = True
            session.winner = opponent
            session.loser = username
            session.surrendered_by = username

            self.db.update_game_stats(username, False)
            self.db.update_game_stats(opponent, True)

            message = f"{username} отключился. Победа присуждена {opponent}."

        self._push_state_to_both(session, message=message)
        self._cleanup_session(duel_id)


__all__ = ["DuelManager", "DuelInvite", "DuelSession"]