import random
from typing import Dict, List, Optional, Tuple

from common.models import GameSession
from common.utils import get_resource_dir


class GameManager:
    def __init__(self, database=None, word_list: Optional[List[str]] = None) -> None:
        self.database = database
        self.sessions: Dict[str, GameSession] = {}

        if word_list is None:
            word_list = self._load_words_from_file()

        if not word_list:
            raise RuntimeError("Файл data/words.txt не найден или пуст")

        self.word_list = [
            word.upper().strip()
            for word in word_list
            if len(word.strip()) == 5 and word.strip().isalpha()
        ]

        if not self.word_list:
            raise RuntimeError("В words.txt нет подходящих слов из 5 букв")

    def _load_words_from_file(self) -> List[str]:
        words_path = get_resource_dir() / "data" / "words.txt"
        with open(words_path, "r", encoding="utf-8") as f:
            return [line.strip().upper() for line in f if line.strip()]

    def start_game(self, username: str) -> GameSession:
        target_word = random.choice(self.word_list)
        session = GameSession(username=username, target_word=target_word)
        self.sessions[username] = session
        return session

    def get_public_state(self, username: str) -> Optional[dict]:
        session = self.sessions.get(username)
        if session is None:
            return None

        return {
            "username": session.username,
            "attempts": session.attempts,
            "attempts_used": len(session.attempts),
            "attempts_left": max(0, session.max_attempts - len(session.attempts)),
            "max_attempts": session.max_attempts,
            "won": session.won,
            "finished": session.finished,
            "surrendered": session.surrendered,
            "word_length": len(session.target_word),
        }

    def guess(self, username: str, guess_word: str) -> Tuple[bool, str, Optional[dict]]:
        session = self.sessions.get(username)
        if session is None:
            return False, "Сначала запусти игру", None

        if session.finished:
            return False, "Игра уже завершена", None

        guess = guess_word.strip().upper()

        if len(guess) != len(session.target_word):
            return False, "Слово должно быть длиной 5 букв", None

        if not guess.isalpha():
            return False, "Используй только буквы", None

        if guess not in self.word_list:
            return False, "Такого слова нет в словаре", None

        session.attempts.append(guess)
        feedback = self._evaluate_guess(session.target_word, guess)

        outcome = "continue"
        if guess == session.target_word:
            session.won = True
            session.finished = True
            outcome = "win"
            message = "Слово угадано"
        elif len(session.attempts) >= session.max_attempts:
            session.finished = True
            outcome = "loss"
            message = f"Попытки закончились. Загаданное слово: {session.target_word}"
        else:
            message = "Попытка принята"

        if session.finished and self.database is not None and not session.surrendered:
            self.database.update_game_stats(username, session.won)

        stats = {}
        if self.database is not None:
            ok, _, stats = self.database.get_stats(username)
            if not ok:
                stats = {}

        result = {
            "outcome": outcome,
            "guess": guess,
            "feedback": feedback,
            "won": session.won,
            "finished": session.finished,
            "surrendered": session.surrendered,
            "target_word": session.target_word,
            "attempts_used": len(session.attempts),
            "attempts_left": max(0, session.max_attempts - len(session.attempts)),
            "max_attempts": session.max_attempts,
            "stats": stats,
        }

        return True, message, result

    def surrender(self, username: str) -> Tuple[bool, str, Optional[dict]]:
        session = self.sessions.get(username)
        if session is None:
            return False, "Сначала запусти игру", None

        if session.finished:
            return False, "Игра уже завершена", None

        session.surrendered = True
        session.finished = True
        session.won = False

        if self.database is not None:
            self.database.update_game_stats(username, False)

        stats = {}
        if self.database is not None:
            ok, _, stats = self.database.get_stats(username)
            if not ok:
                stats = {}

        result = {
            "outcome": "surrender",
            "guess": None,
            "feedback": [],
            "won": False,
            "finished": True,
            "surrendered": True,
            "target_word": session.target_word,
            "attempts_used": len(session.attempts),
            "attempts_left": max(0, session.max_attempts - len(session.attempts)),
            "max_attempts": session.max_attempts,
            "stats": stats,
        }
        return True, "Игра завершена досрочно", result

    def _evaluate_guess(self, target_word: str, guess_word: str) -> List[dict]:
        target_chars = list(target_word)
        guess_chars = list(guess_word)

        statuses = ["absent"] * len(target_chars)
        remaining = {}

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