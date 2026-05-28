import tkinter as tk
from tkinter import messagebox
from typing import Any, Dict, List, Optional

import customtkinter as ctk

from common.protocol import RESP_ERROR, RESP_OK
from common.utils import get_runtime_dir

try:
    from .results_ui import ResultsUI
except ImportError:  # pragma: no cover
    from client.results_ui import ResultsUI


BG = "#0f1115"
CARD = "#151922"
CELL_BG = "#1b1f2a"
BORDER = "#353c4f"
TEXT = "#f2f2f2"
MUTED = "#b8bcc8"
GREEN = "#6BAA64"
YELLOW = "#C9B458"
ABSENT = "#6B6B6B"
WHITE = "#FFFFFF"
TEXT_DARK = "#1f1f1f"
ACCENT = "#2563eb"

RU_KEYS = set("ЙЦУКЕНГШЩЗХЪФЫВАПРОЛДЖЭЯЧСМИТЬБЮ")


class GameUI(ctk.CTkToplevel):
    def __init__(
        self,
        master,
        client,
        word_length: int = 5,
        max_attempts: int = 6,
        on_close=None,
        valid_words=None,
        mode: str = "normal",
        challenge: Optional[dict] = None,
        initial_state: Optional[dict] = None,
    ):
        super().__init__(master)
        self.client = client
        self.word_length = word_length
        self.max_attempts = max_attempts
        self.on_close = on_close

        self.mode = mode
        self.challenge = challenge or {}
        self.initial_state = initial_state or {}

        self.challenge_id = self._extract_challenge_id(self.challenge, self.initial_state)
        self.player_username = self._resolve_player_username(self.initial_state, self.challenge, client)
        self.friend_sender = self.challenge.get("sender", "")
        self.friend_receiver = self.challenge.get("receiver", "")
        self.duel_turn_username = self._extract_turn(self.initial_state, self.challenge)
        self.duel_status_text = ""
        self.duel_finished = bool(self.initial_state.get("finished", False))
        self.duel_winner = self.initial_state.get("winner") or self.challenge.get("winner")
        self.input_locked = False
        self._last_duel_attempts_seen = -1

        self.valid_words = valid_words if valid_words is not None else self._load_words_from_file()
        if self.valid_words is None:
            self.valid_words = set()
        else:
            self.valid_words = {w.strip().upper() for w in self.valid_words if w}

        self.title(self._build_title())
        self.geometry("780x900")
        self.resizable(False, False)
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.configure(fg_color=BG)
        self.transient(master)

        self.row_index = 0
        self.col_index = 0
        self.finished = bool(self.initial_state.get("finished", False))
        self.awaiting_response = False

        self.cell_frames: List[List[ctk.CTkFrame]] = []
        self.cell_labels: List[List[ctk.CTkLabel]] = []
        self.row_values: List[List[str]] = [[""] * self.word_length for _ in range(self.max_attempts)]

        self.keyboard_buttons: Dict[str, ctk.CTkButton] = {}
        self.keyboard_status: Dict[str, str] = {}
        self.results_window = None
        self._duel_result_applied = False

        self.container = None
        self.info_label = None
        self.attempts_label = None
        self.turn_label = None
        self.status_label = None
        self.clear_row_btn = None
        self.confirm_btn = None
        self.surrender_btn = None
        self.new_game_btn = None

        self._build_ui()
        self._apply_initial_state()
        self._activate_row(self.row_index if not self.finished else min(self.row_index, self.max_attempts - 1))
        self._sync_top_labels()
        self._sync_input_state()

        self.bind("<KeyPress>", self._on_keypress)
        self.after(50, self.focus_force)

    def _build_title(self) -> str:
        if self.mode == "duel":
            return "Wordle — дуэль"
        if self.mode == "friend_challenge" and self.friend_sender:
            return f"Wordle — слово от {self.friend_sender}"
        return "Wordle — Игра"

    def _extract_challenge_id(self, challenge: dict, state: dict) -> Optional[int]:
        for src in (challenge, state):
            if not isinstance(src, dict):
                continue

            for key in ("challenge_id", "duel_id", "session_id", "id"):
                value = src.get(key)
                if isinstance(value, int):
                    return value
                try:
                    if value is not None:
                        return int(value)
                except Exception:
                    pass

            nested = src.get("state") or src.get("duel_state") or src.get("result")
            if isinstance(nested, dict):
                for key in ("challenge_id", "duel_id", "session_id", "id"):
                    value = nested.get(key)
                    if isinstance(value, int):
                        return value
                    try:
                        if value is not None:
                            return int(value)
                    except Exception:
                        pass
        return None

    def _extract_username(self, state: dict, challenge: dict) -> str:
        for src in (state, challenge):
            if isinstance(src, dict):
                for key in ("username", "player_username", "me"):
                    value = src.get(key)
                    if isinstance(value, str) and value.strip():
                        return value.strip()
        return ""

    def _extract_client_username(self, client) -> str:
        for key in ("username", "user_name", "player_username", "name", "login"):
            value = getattr(client, key, "")
            if isinstance(value, str) and value.strip():
                return value.strip()
        return ""

    def _normalize_username(self, value: str) -> str:
        return value.strip().casefold() if isinstance(value, str) else ""

    def _resolve_player_username(self, state: dict, challenge: dict, client) -> str:
        name = self._extract_client_username(client)
        if name:
            return name

        name = self._extract_username(state, challenge)
        if name:
            return name

        nested_state = None
        if isinstance(state, dict):
            nested_state = state.get("state") or state.get("duel_state") or state.get("result")
        if isinstance(nested_state, dict):
            name = self._extract_username(nested_state, nested_state)
            if name:
                return name

        return ""

    def _extract_turn(self, state: dict, challenge: dict) -> str:
        for src in (state, challenge):
            if isinstance(src, dict):
                for key in ("turn_username", "current_turn", "turn", "whose_turn"):
                    value = src.get(key)
                    if isinstance(value, str) and value.strip():
                        return value.strip()
        return ""

    def _load_words_from_file(self):
        words_path = get_runtime_dir() / "data" / "words.txt"
        try:
            with open(words_path, "r", encoding="utf-8") as f:
                return {
                    line.strip().upper()
                    for line in f
                    if line.strip() and len(line.strip()) == self.word_length and line.strip().isalpha()
                }
        except FileNotFoundError:
            return set()

    def _build_ui(self):
        self.container = ctk.CTkFrame(self, fg_color=BG)
        self.container.pack(fill="both", expand=True, padx=16, pady=16)

        title = ctk.CTkLabel(
            self.container,
            text="Wordle",
            text_color=TEXT,
            font=ctk.CTkFont(size=24, weight="bold"),
        )
        title.pack(pady=(10, 2))

        self.info_label = ctk.CTkLabel(
            self.container,
            text=self._info_text(),
            text_color=TEXT,
            font=ctk.CTkFont(size=12),
        )
        self.info_label.pack(pady=(0, 4))

        top_meta = ctk.CTkFrame(self.container, fg_color="transparent")
        top_meta.pack(fill="x", pady=(0, 10))

        self.attempts_label = ctk.CTkLabel(
            top_meta,
            text="",
            text_color=MUTED,
            font=ctk.CTkFont(size=11),
        )
        self.attempts_label.pack(side="left")

        self.turn_label = ctk.CTkLabel(
            top_meta,
            text="",
            text_color=MUTED,
            font=ctk.CTkFont(size=11, weight="bold"),
        )
        self.turn_label.pack(side="right")

        board_frame = ctk.CTkFrame(self.container, fg_color="transparent")
        board_frame.pack(pady=(4, 6))

        for r in range(self.max_attempts):
            row_frame = ctk.CTkFrame(board_frame, fg_color="transparent")
            row_frame.pack(pady=3)

            row_cells = []
            row_labels = []

            for c in range(self.word_length):
                cell = ctk.CTkFrame(
                    row_frame,
                    width=64,
                    height=64,
                    corner_radius=12,
                    fg_color=CELL_BG,
                    border_width=2,
                    border_color=BORDER,
                )
                cell.grid(row=0, column=c, padx=2)
                cell.grid_propagate(False)

                label = ctk.CTkLabel(
                    cell,
                    text="",
                    text_color=TEXT,
                    font=ctk.CTkFont(size=24, weight="bold"),
                )
                label.place(relx=0.5, rely=0.5, anchor="center")

                cell.bind("<Button-1>", lambda event, rr=r, cc=c: self._focus_cell(rr, cc))
                label.bind("<Button-1>", lambda event, rr=r, cc=c: self._focus_cell(rr, cc))

                row_cells.append(cell)
                row_labels.append(label)

            self.cell_frames.append(row_cells)
            self.cell_labels.append(row_labels)

        top_actions = ctk.CTkFrame(self.container, fg_color="transparent")
        top_actions.pack(pady=(8, 6))

        self.clear_row_btn = ctk.CTkButton(
            top_actions,
            text="Стереть строку",
            width=180,
            height=38,
            command=self.clear_row,
        )
        self.clear_row_btn.grid(row=0, column=0, padx=6)

        self.confirm_btn = ctk.CTkButton(
            top_actions,
            text="Подтвердить попытку",
            width=200,
            height=38,
            font=ctk.CTkFont(size=12, weight="bold"),
            command=self.confirm_attempt,
            fg_color=ACCENT,
        )
        self.confirm_btn.grid(row=0, column=1, padx=6)

        self._build_keyboard()

        bottom_actions = ctk.CTkFrame(self.container, fg_color="transparent")
        bottom_actions.pack(pady=(6, 4))

        self.surrender_btn = ctk.CTkButton(
            bottom_actions,
            text="Сдаться",
            width=160,
            height=38,
            fg_color="#8b3a3a",
            hover_color="#a04545",
            command=self.surrender,
        )
        self.surrender_btn.grid(row=0, column=0, padx=8)

        new_game_text = "Новая игра" if self.mode == "normal" else "Закрыть"
        self.new_game_btn = ctk.CTkButton(
            bottom_actions,
            text=new_game_text,
            width=160,
            height=38,
            fg_color=ACCENT,
            hover_color="#1d4ed8",
            command=self.new_game,
        )
        self.new_game_btn.grid(row=0, column=1, padx=8)

        self.status_label = ctk.CTkLabel(
            self.container,
            text="",
            text_color=MUTED,
            font=ctk.CTkFont(size=11),
            wraplength=720,
        )
        self.status_label.pack(pady=(6, 8))

    def _build_keyboard(self):
        kb_frame = ctk.CTkFrame(self.container, fg_color="transparent")
        kb_frame.pack(pady=(0, 4))

        layout = [
            list("ЙЦУКЕНГШЩЗХЪ"),
            list("ФЫВАПРОЛДЖЭ"),
            list("ЯЧСМИТЬБЮ"),
        ]

        for i, row in enumerate(layout):
            row_frame = ctk.CTkFrame(kb_frame, fg_color="transparent")
            row_frame.pack(pady=2)

            if i == 1:
                row_frame.pack_configure(padx=18)
            elif i == 2:
                row_frame.pack_configure(padx=52)

            if i == 2:
                back_btn = ctk.CTkButton(
                    row_frame,
                    text="⌫",
                    width=52,
                    height=34,
                    corner_radius=8,
                    font=ctk.CTkFont(size=12, weight="bold"),
                    fg_color="#e7e7e7",
                    text_color=TEXT_DARK,
                    hover_color="#d7d7d7",
                    command=self.backspace,
                )
                back_btn.pack(side="left", padx=(0, 4), pady=2)

            for letter in row:
                btn = ctk.CTkButton(
                    row_frame,
                    text=letter,
                    width=34,
                    height=34,
                    corner_radius=8,
                    font=ctk.CTkFont(size=11, weight="bold"),
                    fg_color="#e7e7e7",
                    text_color=TEXT_DARK,
                    hover_color="#d7d7d7",
                    command=lambda ch=letter: self.press_letter(ch),
                )
                btn.pack(side="left", padx=2, pady=2)
                self.keyboard_buttons[letter] = btn
                self.keyboard_status[letter] = "unused"

    def _info_text(self) -> str:
        if self.mode == "duel":
            return "Дуэль: ввод доступен только на своём ходу"
        if self.mode == "friend_challenge":
            return "Слово от друга"
        return "Введите слово и нажмите «Подтвердить попытку»"

    def _apply_initial_state(self):
        state = self.initial_state if isinstance(self.initial_state, dict) else {}
        attempts = state.get("attempts") or state.get("history") or []
        if isinstance(attempts, list) and attempts:
            self._apply_duel_snapshot(state)

        if self.mode == "duel":
            if not self.player_username:
                self.player_username = self._extract_client_username(self.client)
            if not self.duel_turn_username:
                self.duel_turn_username = self._extract_turn(state, self.challenge)

    def _normalize_attempt(self, item: Any) -> Dict[str, Any]:
        if isinstance(item, dict):
            guess = (item.get("guess") or item.get("word") or item.get("text") or "").strip().upper()
            owner = (item.get("owner") or item.get("username") or item.get("player") or item.get("by") or "").strip()
            feedback = item.get("feedback") or item.get("cells") or item.get("result") or []
            if isinstance(feedback, dict):
                feedback = feedback.get("feedback") or []
            if not isinstance(feedback, list):
                feedback = []
            return {"guess": guess, "owner": owner, "feedback": feedback}
        if isinstance(item, str):
            return {"guess": item.strip().upper(), "owner": "", "feedback": []}
        return {"guess": "", "owner": "", "feedback": []}

    def _reset_board_visuals(self):
        for r in range(self.max_attempts):
            for c in range(self.word_length):
                self.cell_frames[r][c].configure(fg_color=CELL_BG, border_color=BORDER)
                self.cell_labels[r][c].configure(text="", text_color=TEXT)
                self.row_values[r][c] = ""

    def _reset_keyboard(self):
        for letter, btn in self.keyboard_buttons.items():
            self.keyboard_status[letter] = "unused"
            btn.configure(
                state="normal",
                fg_color="#e7e7e7",
                hover_color="#d7d7d7",
                text_color=TEXT_DARK,
            )

    def _paint_keyboard_letter(self, letter: str, status: str):
        btn = self.keyboard_buttons.get(letter)
        if not btn:
            return

        current = self.keyboard_status.get(letter, "unused")
        rank = {"unused": 0, "absent": 1, "present": 2, "correct": 3}

        if rank.get(status, 0) < rank.get(current, 0):
            return

        self.keyboard_status[letter] = status

        if status == "correct":
            btn.configure(fg_color=GREEN, hover_color=GREEN, text_color=WHITE)
        elif status == "present":
            btn.configure(fg_color=YELLOW, hover_color=YELLOW, text_color=TEXT_DARK)
        else:
            btn.configure(fg_color=ABSENT, hover_color=ABSENT, text_color=WHITE)

    def _paint_attempt(self, row: int, guess: str, feedback: List[Any], owner: str = ""):
        if row >= self.max_attempts:
            return

        guess = (guess or "").strip().upper()
        for c in range(self.word_length):
            letter = guess[c] if c < len(guess) else ""
            status = ""
            if isinstance(feedback, list) and c < len(feedback):
                item = feedback[c]
                if isinstance(item, dict):
                    letter = (item.get("letter") or letter).upper()
                    status = item.get("status", "")
                elif isinstance(item, str):
                    status = item

            self.row_values[row][c] = letter
            self.cell_labels[row][c].configure(text=letter, text_color=TEXT)

            if status == "correct":
                cell_color = GREEN
                text_color = WHITE
            elif status == "present":
                cell_color = YELLOW
                text_color = TEXT_DARK
            elif status == "absent":
                cell_color = ABSENT
                text_color = WHITE
            else:
                cell_color = CELL_BG
                text_color = TEXT

            self.cell_frames[row][c].configure(fg_color=cell_color, border_color=cell_color if status else BORDER)
            self.cell_labels[row][c].configure(text_color=text_color)

            if letter:
                self._paint_keyboard_letter(letter, status or "unused")

    def _sync_top_labels(self):
        attempts_text = f"Попытка: {min(self.row_index + 1, self.max_attempts)}/{self.max_attempts}"
        self.attempts_label.configure(text=attempts_text)

        if self.mode == "duel":
            turn_name = self.duel_turn_username or "—"
            self.turn_label.configure(text=f"Сейчас ход: {turn_name}")
        else:
            self.turn_label.configure(text="")

        if not self.status_label.cget("text"):
            self.status_label.configure(text=self._info_text())

    def _is_my_turn(self) -> bool:
        if self.mode != "duel":
            return True

        if not self.player_username:
            return True

        if not self.duel_turn_username:
            return True

        return self._normalize_username(self.player_username) == self._normalize_username(self.duel_turn_username)

    def _sync_input_state(self):
        if self.finished or self.duel_finished:
            self._disable_input()
            return

        if self.mode == "duel" and not self._is_my_turn():
            self.input_locked = True
            self._disable_input()
            self.status_label.configure(text=f"Ожидаю ход игрока {self.duel_turn_username or '—'}")
            return

        self.input_locked = False
        self._enable_input()
        if self.mode == "duel":
            self.status_label.configure(text=self.duel_status_text or "Ваш ход")
        elif not self.status_label.cget("text"):
            self.status_label.configure(text=self._info_text())

    def _enable_input(self):
        self.confirm_btn.configure(state="normal")
        self.surrender_btn.configure(state="normal")
        self.clear_row_btn.configure(state="normal")

        for btn in self.keyboard_buttons.values():
            btn.configure(state="normal")

        self.new_game_btn.configure(state="normal")

    def _disable_input(self):
        self.confirm_btn.configure(state="disabled")
        self.surrender_btn.configure(state="disabled")
        self.clear_row_btn.configure(state="disabled")

        for btn in self.keyboard_buttons.values():
            btn.configure(state="disabled")

        self.new_game_btn.configure(state="normal")

    def _activate_row(self, row: int):
        self.row_index = max(0, min(row, self.max_attempts - 1))
        self.col_index = 0

        if self.row_index >= self.max_attempts:
            return

        for c in range(self.word_length):
            if not self.row_values[self.row_index][c]:
                self.cell_frames[self.row_index][c].configure(fg_color=CELL_BG, border_color="#4F86F7")
                self.cell_labels[self.row_index][c].configure(text="", text_color=TEXT)
            else:
                self.cell_frames[self.row_index][c].configure(border_color="#4F86F7")

        self._sync_top_labels()

    def _focus_cell(self, row: int, col: int):
        if self.finished or self.awaiting_response or self.input_locked:
            return

        if row != self.row_index:
            row = self.row_index

        col = max(0, min(col, self.word_length - 1))
        self.col_index = col

    def _set_cell(self, row: int, col: int, ch: str):
        self.row_values[row][col] = ch
        self.cell_labels[row][col].configure(text=ch, text_color=TEXT)

    def _clear_results_window(self):
        if self.results_window is not None and self.results_window.winfo_exists():
            self.results_window.destroy()
        self.results_window = None

    def _show_results_window(self, title, subtitle, stats, target_word, restart_text="Закрыть"):
        self._clear_results_window()
        self.results_window = ResultsUI(
            self,
            title=title,
            subtitle=subtitle,
            target_word=target_word,
            stats=stats or {},
            on_exit=self.close,
            on_restart=self.close,
            restart_text=restart_text,
        )

    def _finish_game(self, title, subtitle, stats=None, target_word=None, delay=0):
        self.finished = True
        self.awaiting_response = False
        self.duel_finished = True if self.mode == "duel" else self.duel_finished
        self._disable_input()

        if self.mode == "duel":
            self.after(
                delay,
                lambda: self._show_results_window(
                    title=title,
                    subtitle=subtitle,
                    stats=stats or {},
                    target_word=target_word,
                    restart_text="Закрыть",
                ),
            )
            return

        self.after(
            delay,
            lambda: self._show_results_window(
                title=title,
                subtitle=subtitle,
                stats=stats or {},
                target_word=target_word,
                restart_text="Заново",
            ),
        )

    def _client_send_guess(self, guess: str):
        if self.mode == "duel" and self.challenge_id is not None:
            self.client.duel_guess(self.challenge_id, guess)
        elif self.mode == "friend_challenge" and self.challenge_id is not None:
            self.client.guess(guess, challenge_id=self.challenge_id)
        else:
            self.client.guess(guess)

    def _client_surrender(self):
        if self.mode == "duel" and self.challenge_id is not None:
            self.client.duel_surrender(self.challenge_id)
        elif self.mode == "friend_challenge" and self.challenge_id is not None:
            self.client.surrender(challenge_id=self.challenge_id)
        else:
            self.client.surrender()

    def _extract_duel_snapshot(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        if not isinstance(payload, dict):
            return {}

        # Start from the outer payload so top-level keys like "stats" survive.
        snapshot: Dict[str, Any] = dict(payload)

        def merge_source(src: Any) -> None:
            if not isinstance(src, dict):
                return
            snapshot.update(src)

            nested = src.get("state")
            if isinstance(nested, dict):
                snapshot.update(nested)

            nested = src.get("duel_state")
            if isinstance(nested, dict):
                snapshot.update(nested)

            nested = src.get("result")
            if isinstance(nested, dict):
                snapshot.update(nested)

        for key in ("state", "duel_state", "result"):
            merge_source(payload.get(key))

        return snapshot

    def _is_duel_state_like(self, payload: Dict[str, Any]) -> bool:
        if not isinstance(payload, dict):
            return False

        if payload.get("command") in ("DUEL_STATE", "DUEL_START", "DUEL_FINISHED"):
            return True

        for key in (
            "duel_id",
            "invite_id",
            "current_turn",
            "turn_username",
            "next_turn",
            "attempts",
            "attempts_total",
            "history",
            "finished",
            "winner",
            "loser",
            "guess",
            "feedback",
            "your_turn",
            "outcome",
        ):
            if key in payload:
                return True

        return False

    def _render_duel_state(self, state: Dict[str, Any]):
        attempts = state.get("attempts") or state.get("history") or []
        if not isinstance(attempts, list):
            attempts = []

        self._reset_board_visuals()
        self._reset_keyboard()

        for idx, attempt in enumerate(attempts[: self.max_attempts]):
            normalized = self._normalize_attempt(attempt)
            self._paint_attempt(
                idx,
                normalized.get("guess", ""),
                normalized.get("feedback", []),
                owner=normalized.get("owner", ""),
            )

        self.row_index = min(len(attempts), self.max_attempts - 1)
        if len(attempts) >= self.max_attempts:
            self.row_index = self.max_attempts - 1
        self.col_index = 0

        self.duel_turn_username = (
            state.get("current_turn")
            or state.get("turn_username")
            or state.get("turn")
            or self.duel_turn_username
        )
        self.duel_status_text = state.get("status_text") or state.get("message") or self.duel_status_text
        self.duel_winner = state.get("winner") or self.duel_winner
        self.duel_finished = bool(state.get("finished", False))
        self.finished = self.duel_finished
        self._last_duel_attempts_seen = len(attempts)

        if self.duel_finished:
            winner = self.duel_winner or state.get("winner_name") or ""
            target_word = state.get("target_word") or state.get("revealed_word") or "—"
            stats = state.get("stats") or {}

            if winner:
                if self._normalize_username(winner) == self._normalize_username(self.player_username):
                    title = "ПОБЕДА"
                    subtitle = f"Ты победил. Победитель: {winner}. Слово: {target_word}"
                else:
                    title = "ПОРАЖЕНИЕ"
                    subtitle = f"Победил: {winner}. Слово: {target_word}"
            else:
                title = "ПОРАЖЕНИЕ"
                subtitle = f"Слово не угадано. Ответ: {target_word}"

            self._finish_game(title, subtitle, stats=stats, target_word=target_word, delay=0)
            return

        self._sync_top_labels()
        self._sync_input_state()

        if self.mode == "duel" and self._is_my_turn():
            self._activate_row(self.row_index)

    def handle_server_response(self, payload):
        if payload is None:
            self.awaiting_response = False
            self._restore_input_after_warning()
            return

        if not isinstance(payload, dict):
            self.awaiting_response = False
            self.status_label.configure(text="Некорректный ответ от сервера")
            self._restore_input_after_warning()
            return

        message = payload.get("message", "")
        result = payload.get("result")
        command = payload.get("command")

        if self.mode == "duel" and (self._is_duel_state_like(payload) or command in ("DUEL_STATE", "DUEL_START", "DUEL_FINISHED")):
            snapshot = self._extract_duel_snapshot(payload)
            if snapshot:
                current_attempts = snapshot.get("attempts") or snapshot.get("history") or []
                if not isinstance(current_attempts, list):
                    current_attempts = []
                if len(current_attempts) < self._last_duel_attempts_seen:
                    return

                self.awaiting_response = False
                self._render_duel_state(snapshot)
                return

        status = payload.get("status")

        if status == RESP_ERROR:
            self.awaiting_response = False
            self.status_label.configure(text=message or "Операция не выполнена")
            self._restore_input_after_warning()
            return

        if status != RESP_OK:
            self.awaiting_response = False
            self.status_label.configure(text=message or "Неизвестный ответ от сервера")
            self._restore_input_after_warning()
            return

        if self.mode == "duel":
            snapshot = self._extract_duel_snapshot(payload)
            if snapshot:
                current_attempts = snapshot.get("attempts") or snapshot.get("history") or []
                if not isinstance(current_attempts, list):
                    current_attempts = []

                if len(current_attempts) < self._last_duel_attempts_seen:
                    return

                self.awaiting_response = False
                self._render_duel_state(snapshot)
                return

            if isinstance(result, dict):
                self.awaiting_response = False
                self._render_duel_state(result)
                return

            if any(
                key in payload
                for key in (
                    "guess",
                    "feedback",
                    "turn_username",
                    "current_turn",
                    "next_turn",
                    "winner",
                    "attempts",
                    "finished",
                    "owner",
                )
            ):
                self.awaiting_response = False
                self._render_duel_state(payload)
                return

            self.awaiting_response = False
            if message:
                self.status_label.configure(text=message)
            self._sync_top_labels()
            self._sync_input_state()
            return

        if result is not None:
            self._apply_normal_result(result)
            return

        if message:
            self.status_label.configure(text=message)

    def _apply_normal_result(self, result: Dict[str, Any]):
        outcome = result.get("outcome", "continue")
        feedback = result.get("feedback", [])
        won = bool(result.get("won", False))
        finished = bool(result.get("finished", False))
        target_word = result.get("target_word")
        stats = result.get("stats", {})
        guess = (result.get("guess") or "").strip().upper()

        if guess:
            self._paint_attempt(self.row_index, guess, feedback, owner=self.player_username or "")

        self.awaiting_response = False

        if outcome in ("win", "victory") or won:
            self.finished = True
            self._finish_game(
                "ПОБЕДА",
                f"Слово угадано за {result.get('attempts_used', self.row_index + 1)} попыток",
                stats=stats,
                target_word=target_word or guess,
                delay=0,
            )
            return

        if outcome in ("loss", "defeat") or (finished and not won):
            self.finished = True
            self._finish_game(
                "ПОРАЖЕНИЕ",
                f"Слово не угадано. Ответ: {target_word or '—'}",
                stats=stats,
                target_word=target_word,
                delay=0,
            )
            return

        if outcome == "surrender":
            self.finished = True
            self._finish_game(
                "ПОРАЖЕНИЕ",
                f"Ты сдался. Ответ: {target_word or '—'}",
                stats=stats,
                target_word=target_word,
                delay=0,
            )
            return

        if self.row_index < self.max_attempts - 1:
            self.row_index += 1
            self.col_index = 0
            self._activate_row(self.row_index)

        self.status_label.configure(text=result.get("message", "Попытка принята"))
        self._sync_input_state()
        self._sync_top_labels()

    def _restore_input_after_warning(self):
        if self.finished or self.duel_finished:
            return
        self.after(0, self._sync_input_state)

    def _on_keypress(self, event):
        if self.finished or self.awaiting_response or self.input_locked:
            return "break"

        key = event.keysym

        if key == "BackSpace":
            self.backspace()
            return "break"

        if key == "Left":
            self._focus_cell(self.row_index, self.col_index - 1)
            return "break"

        if key == "Right":
            self._focus_cell(self.row_index, self.col_index + 1)
            return "break"

        if key == "Return":
            self.confirm_attempt()
            return "break"

        ch = event.char.upper() if event.char else ""
        if len(ch) == 1 and ch in RU_KEYS:
            self.press_letter(ch)
            return "break"

        return "break"

    def press_letter(self, letter):
        if self.finished or self.awaiting_response or self.input_locked:
            return

        if self.row_index >= self.max_attempts:
            return

        if self.col_index >= self.word_length:
            return

        self._set_cell(self.row_index, self.col_index, letter)

        if self.col_index < self.word_length - 1:
            self._focus_cell(self.row_index, self.col_index + 1)

    def backspace(self):
        if self.finished or self.awaiting_response or self.input_locked:
            return

        row = self.row_index
        if row >= self.max_attempts:
            return

        col = self.col_index
        if col >= 0 and self.row_values[row][col]:
            self.row_values[row][col] = ""
            self.cell_labels[row][col].configure(text="", text_color=TEXT)
            self._focus_cell(row, col)
        elif col > 0:
            prev = col - 1
            self.row_values[row][prev] = ""
            self.cell_labels[row][prev].configure(text="", text_color=TEXT)
            self._focus_cell(row, prev)

    def clear_row(self):
        if self.finished or self.awaiting_response or self.input_locked:
            return
        for c in range(self.word_length):
            self.row_values[self.row_index][c] = ""
            self.cell_labels[self.row_index][c].configure(text="", text_color=TEXT)
            self.cell_frames[self.row_index][c].configure(fg_color=CELL_BG, border_color="#4F86F7")
        self.col_index = 0
        self._focus_cell(self.row_index, 0)

    def confirm_attempt(self):
        if self.finished or self.awaiting_response or self.input_locked:
            return

        guess = "".join(self.row_values[self.row_index]).strip().upper()

        if len(guess) != self.word_length or any(not ch for ch in guess):
            messagebox.showwarning("Внимание", f"Заполни все {self.word_length} клеток")
            return

        if not all(ch in RU_KEYS for ch in guess):
            messagebox.showwarning("Внимание", "Используй русские буквы")
            return

        if self.valid_words and guess not in self.valid_words:
            messagebox.showwarning("Внимание", "Такого слова нет в словаре")
            return

        if self.mode == "duel" and not self._is_my_turn():
            self.status_label.configure(text=f"Сейчас ход {self.duel_turn_username or '—'}.")
            self._sync_input_state()
            return

        self.awaiting_response = True
        self.status_label.configure(text="Отправка...")
        self._disable_input()
        try:
            self._client_send_guess(guess)
        except Exception as e:
            self.awaiting_response = False
            self.status_label.configure(text=f"Не удалось отправить попытку: {e}")
            self._sync_input_state()

    def surrender(self):
        if self.finished or self.awaiting_response or self.input_locked:
            return

        self.awaiting_response = True
        self.status_label.configure(text="Сдаюсь...")
        self._disable_input()
        try:
            self._client_surrender()
        except Exception as e:
            self.awaiting_response = False
            self.status_label.configure(text=f"Не удалось сдаться: {e}")
            self._sync_input_state()

    def new_game(self):
        if self.awaiting_response:
            return

        if self.mode == "duel":
            self.close()
            return

        client = self.client
        self._clear_results_window()
        self.close()

        try:
            client.start_game()
        except Exception as e:
            print("[GAME] Не удалось начать новую игру:", e)

    def close(self):
        try:
            self.unbind("<KeyPress>")
        except Exception:
            pass

        self._clear_results_window()

        if self.on_close:
            try:
                self.on_close()
            except Exception:
                pass

        self.destroy()


__all__ = ["GameUI"]