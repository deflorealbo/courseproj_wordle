
import tkinter as tk
from tkinter import messagebox
from typing import List

import customtkinter as ctk

from common.protocol import (
    RESP_OK,
    CMD_START_GAME,
    CMD_GUESS,
    CMD_SURRENDER,
    CMD_SEND_FRIEND_REQUEST,
    CMD_LIST_FRIENDS,
    CMD_GET_STATS,
    CMD_GET_RANKING,
    CMD_LIST_FRIEND_REQUESTS,
    CMD_RESPOND_FRIEND_REQUEST,
    CMD_DELETE_FRIEND,
    CMD_CREATE_FRIEND_WORD,
    CMD_LIST_FRIEND_WORDS,
    CMD_CREATE_DUEL_INVITE,
    CMD_DUEL_INVITE_REJECTED,
    CMD_DUEL_INVITE_TIMEOUT,
)
from client.friend_invite_window import FriendRequestsWindow
from client.friend_windows import CreateFriendWordWindow, PlayWithFriendWindow
BG = "#0f1115"
CARD = "#151922"
TEXT = "#f2f2f2"
MUTED = "#b8bcc8"
ACCENT = "#2563eb"


class MainUI(ctk.CTkFrame):
    def __init__(self, root, client, username, on_start_game, on_play_duel=None):
        super().__init__(root, fg_color=BG)
        self.root = root
        self.client = client
        self.username = username
        self.on_start_game = on_start_game
        self.on_play_duel = on_play_duel

        self.game_window = None
        self.duel_window = None
        self.play_with_friend_window = None
        self.selected_friend = tk.StringVar(value="")
        self.friends_cache: List[str] = []
        self.friend_requests_window = None
        self.create_friend_word_window = None

        self.root.title("Wordle Network — Меню")
        self.root.geometry("1120x800")
        self.root.resizable(False, False)
        self._build_ui()
        self.pack(fill="both", expand=True)
        self.refresh_all()

    def _build_ui(self):
        wrapper = ctk.CTkFrame(self, fg_color=BG)
        wrapper.pack(fill="both", expand=True, padx=18, pady=18)

        header = ctk.CTkFrame(wrapper, fg_color="transparent")
        header.pack(fill="x", pady=(0, 12))
        ctk.CTkLabel(
            header,
            text=f"Привет, {self.username}",
            text_color=TEXT,
            font=ctk.CTkFont(size=24, weight="bold"),
        ).pack(side="left", anchor="w")
        ctk.CTkButton(
            header,
            text="Обновить",
            width=120,
            fg_color=ACCENT,
            command=self.refresh_all,
        ).pack(side="right")

        content = ctk.CTkFrame(wrapper, fg_color="transparent")
        content.pack(fill="both", expand=True)

        left = ctk.CTkFrame(content, fg_color=CARD, corner_radius=18, width=340)
        left.pack(side="left", fill="y", padx=(0, 14), pady=4)
        left.pack_propagate(False)
        right = ctk.CTkFrame(content, fg_color=CARD, corner_radius=18)
        right.pack(side="left", fill="both", expand=True, pady=4)

        ctk.CTkLabel(
            left,
            text="Профиль",
            text_color=TEXT,
            font=ctk.CTkFont(size=18, weight="bold"),
        ).pack(anchor="w", padx=16, pady=(16, 8))
        self.own_stats_label = ctk.CTkLabel(
            left,
            text="Нет статистики",
            text_color=MUTED,
            justify="left",
            anchor="w",
            wraplength=290,
        )
        self.own_stats_label.pack(fill="x", padx=16, pady=(0, 8))

        self.duel_status_label = ctk.CTkLabel(
            left,
            text="Ожидание приглашений: нет",
            text_color=MUTED,
            justify="left",
            anchor="w",
            wraplength=290,
        )
        self.duel_status_label.pack(fill="x", padx=16, pady=(0, 10))

        self.start_btn = ctk.CTkButton(
            left,
            text="Начать игру",
            command=self.start_game,
            fg_color=ACCENT,
        )
        self.start_btn.pack(fill="x", padx=16, pady=(0, 8))

        self.play_friend_btn = ctk.CTkButton(
            left,
            text="Играть с другом",
            command=self.open_play_with_friend,
            fg_color="#374151",
        )
        self.play_friend_btn.pack(fill="x", padx=16, pady=(0, 12))

        ctk.CTkLabel(
            left,
            text="Друзья",
            text_color=TEXT,
            font=ctk.CTkFont(size=18, weight="bold"),
        ).pack(anchor="w", padx=16, pady=(0, 6))

        self.friend_entry = ctk.CTkEntry(left, placeholder_text="Имя друга")
        self.friend_entry.pack(fill="x", padx=16, pady=(0, 6))

        self.send_request_btn = ctk.CTkButton(
            left,
            text="Отправить запрос",
            command=self.add_friend,
        )
        self.send_request_btn.pack(fill="x", padx=16, pady=(0, 6))

        self.requests_btn = ctk.CTkButton(
            left,
            text="Запросы в друзья",
            command=self.open_friend_requests,
        )
        self.requests_btn.pack(fill="x", padx=16, pady=(0, 8))

        self.friends_box = ctk.CTkFrame(left, fg_color="#1a1f2a", corner_radius=14, height=90)
        self.friends_box.pack(fill="x", padx=16, pady=(0, 4))
        self.friends_box.pack_propagate(False)
        self.friends_scroll = ctk.CTkScrollableFrame(self.friends_box, fg_color="transparent")
        self.friends_scroll.pack(fill="both", expand=True)

        self.selected_friend_label = ctk.CTkLabel(
            left,
            text="Выбран друг: —",
            text_color=MUTED,
            anchor="w",
        )
        self.selected_friend_label.pack(fill="x", padx=16, pady=(2, 2))

        self.friend_stats_btn = ctk.CTkButton(
            left,
            text="Статистика друга",
            height=28,
            command=self.show_friend_stats,
        )
        self.friend_stats_btn.pack(fill="x", padx=16, pady=(0, 3))

        self.create_word_btn = ctk.CTkButton(
            left,
            text="Загадать слово",
            height=28,
            command=self.open_create_friend_word,
        )
        self.create_word_btn.pack(fill="x", padx=16, pady=(0, 4))

        self.friend_stats_label = ctk.CTkLabel(
            left,
            text="Статистика друга появится здесь",
            text_color=MUTED,
            justify="left",
            anchor="w",
            wraplength=200,
            height=120,
        )
        self.friend_stats_label.pack(fill="x", padx=16, pady=(0, 10))

        ctk.CTkLabel(
            right,
            text="Рейтинг друзей",
            text_color=TEXT,
            font=ctk.CTkFont(size=18, weight="bold"),
        ).pack(anchor="w", padx=16, pady=(16, 8))
        self.ranking_scroll = ctk.CTkScrollableFrame(right, fg_color="#1a1f2a", corner_radius=14, height=220)
        self.ranking_scroll.pack(fill="x", padx=16, pady=(0, 12))

        ctk.CTkLabel(
            right,
            text="Слова от друзей",
            text_color=TEXT,
            font=ctk.CTkFont(size=18, weight="bold"),
        ).pack(anchor="w", padx=16, pady=(0, 8))
        self.friend_words_scroll = ctk.CTkScrollableFrame(right, fg_color="#1a1f2a", corner_radius=14)
        self.friend_words_scroll.pack(fill="both", expand=True, padx=16, pady=(0, 16))

    def set_duel_status(self, text: str):
        self.duel_status_label.configure(
            text=text or "Ожидание приглашений: нет",
            text_color=TEXT if text else MUTED,
        )

    def refresh_all(self):
        self.refresh_friends()
        self.refresh_stats()
        self.refresh_ranking()
        self.refresh_friend_requests()
        self.refresh_friend_words()

    def start_game(self):
        self.client.start_game()

    def add_friend(self):
        friend_username = self.friend_entry.get().strip()
        if not friend_username:
            self.set_duel_status("Введите имя друга перед отправкой запроса.")
            return
        self.client.add_friend(friend_username)

    def open_friend_requests(self):
        if self.friend_requests_window is not None and self.friend_requests_window.winfo_exists():
            self.friend_requests_window.lift()
            self.friend_requests_window.focus_force()
            return
        self.friend_requests_window = FriendRequestsWindow(
            self.root,
            self.client,
            on_close=lambda: setattr(self, "friend_requests_window", None),
        )

    def open_create_friend_word(self):
        friend = self.selected_friend.get().strip()
        if not friend:
            self.set_duel_status("Сначала выбери друга из списка.")
            return
        if self.create_friend_word_window is not None and self.create_friend_word_window.winfo_exists():
            self.create_friend_word_window.lift()
            self.create_friend_word_window.focus_force()
            return
        self.create_friend_word_window = CreateFriendWordWindow(
            self.root,
            self.client,
            friend,
            on_close=lambda: setattr(self, "create_friend_word_window", None),
        )

    def open_play_with_friend(self):
        if not self.friends_cache:
            self.set_duel_status("Сначала загрузи список друзей.")
            return
        if self.play_with_friend_window is not None and self.play_with_friend_window.winfo_exists():
            self.play_with_friend_window.lift()
            self.play_with_friend_window.focus_force()
            return

        self.set_duel_status("Выбери друга и отправь приглашение.")
        self.play_with_friend_window = PlayWithFriendWindow(
            self.root,
            self.client,
            self.friends_cache,
            on_invite=self.client.create_duel_invite,
            on_close=lambda: setattr(self, "play_with_friend_window", None),
        )

    def open_friend_challenge_game(self, challenge: dict):
        if self.game_window is not None and self.game_window.winfo_exists():
            try:
                self.game_window.destroy()
            except Exception:
                pass
        self.game_window = self.on_start_game(
            word_length=5,
            game_state=challenge,
            mode="friend_challenge",
            challenge=challenge,
        )

    def refresh_friends(self):
        self.client.list_friends()

    def refresh_stats(self):
        self.client.get_stats()

    def refresh_ranking(self):
        self.client.get_ranking()

    def refresh_friend_requests(self):
        self.client.list_friend_requests()

    def refresh_friend_words(self):
        self.client.list_friend_words()

    def select_friend(self, friend_username: str):
        self.selected_friend.set(friend_username)
        self.selected_friend_label.configure(text=f"Выбран друг: {friend_username}")

    def show_friend_stats(self):
        friend = self.selected_friend.get().strip()
        if not friend:
            self.set_duel_status("Сначала выбери друга из списка.")
            return
        self.client.get_stats(friend)

    def delete_friend(self, friend_username: str):
        friend = (friend_username or "").strip()
        if not friend:
            self.set_duel_status("Сначала выбери друга.")
            return
        if not messagebox.askyesno("Подтверждение", f"Удалить друга {friend}?"):
            return
        self.client.delete_friend(friend)

    def handle_packet(self, packet):
        self.root.after(0, self._handle_packet_ui, packet)

    def _handle_packet_ui(self, packet):
        payload = packet.get("payload", {})
        status = payload.get("status")
        message = payload.get("message", "")
        command = payload.get("command")

        if command in (CMD_GUESS, CMD_SURRENDER):
            if self.game_window is not None and self.game_window.winfo_exists():
                try:
                    self.game_window.handle_server_response(payload)
                except Exception as e:
                    print("[UI] Game handler error:", e)
                self.refresh_friend_words()
            if status != RESP_OK and message:
                self.set_duel_status(message)
            return

        if command == CMD_CREATE_DUEL_INVITE:
            if status == RESP_OK:
                friend = payload.get("friend_username") or payload.get("receiver") or "друг"
                self.set_duel_status(f"Приглашение отправлено пользователю {friend}. Ожидаю ответ.")
            else:
                self.set_duel_status(message or "Не удалось отправить приглашение.")
            return

        if command == CMD_START_GAME:
            word_length = payload.get("word_length", 5)
            game_state = payload.get("game_state", {})
            if self.game_window is not None and self.game_window.winfo_exists():
                try:
                    self.game_window.destroy()
                except Exception:
                    pass
            self.game_window = self.on_start_game(
                word_length=word_length,
                game_state=game_state,
                mode="normal",
                challenge=None,
            )
            return

        if command == CMD_SEND_FRIEND_REQUEST:
            self.friend_entry.delete(0, tk.END)
            self.set_duel_status(message or "Запрос отправлен.")
            return

        if command == CMD_LIST_FRIENDS:
            self.update_friends_list(payload.get("friends", []))
            return

        if command == CMD_GET_STATS:
            self.update_stats(payload.get("stats", {}), payload.get("target_username"))
            return

        if command == CMD_GET_RANKING:
            self.update_ranking(payload.get("ranking", []))
            return

        if command == CMD_LIST_FRIEND_REQUESTS:
            self.update_friend_requests(payload.get("requests", []))
            return

        if command == CMD_RESPOND_FRIEND_REQUEST:
            self.refresh_friends()
            self.refresh_ranking()
            self.refresh_friend_requests()
            self.refresh_friend_words()
            self.set_duel_status(message or "Готово")
            return

        if command == CMD_DELETE_FRIEND:
            self.refresh_friends()
            self.refresh_ranking()
            self.refresh_friend_words()
            self.set_duel_status(message or "Друг удалён")
            return

        if command == CMD_CREATE_FRIEND_WORD:
            self.refresh_friend_words()
            self.set_duel_status(message or "Слово создано")
            if self.create_friend_word_window is not None and self.create_friend_word_window.winfo_exists():
                try:
                    self.create_friend_word_window.close()
                except Exception:
                    pass
            return

        if command == CMD_LIST_FRIEND_WORDS:
            self.update_friend_words(payload.get("challenges", []))
            return

        if command == CMD_DUEL_INVITE_REJECTED:
            self.set_duel_status(message or "Друг не хочет присоединяться. Попробуй пригласить другого друга.")
            return

        if command == CMD_DUEL_INVITE_TIMEOUT:
            self.set_duel_status(message or "Время ожидания ответа истекло. Попробуй пригласить другого друга.")
            return

    def update_friends_list(self, friends):
        self.friends_cache = list(friends)
        for widget in self.friends_scroll.winfo_children():
            widget.destroy()

        if not friends:
            ctk.CTkLabel(
                self.friends_scroll,
                text="Друзей пока нет",
                text_color=MUTED,
            ).pack(anchor="w", padx=12, pady=6)
            self.selected_friend.set("")
            self.selected_friend_label.configure(text="Выбран друг: —")
            return

        for friend in friends:
            row = ctk.CTkFrame(self.friends_scroll, fg_color="#202636", corner_radius=10)
            row.pack(fill="x", padx=8, pady=2)
            ctk.CTkButton(
                row,
                text=friend,
                anchor="w",
                fg_color="transparent",
                hover_color="#2a3144",
                font=ctk.CTkFont(size=11),
                height=24,
                command=lambda u=friend: self.select_friend(u),
            ).pack(side="left", fill="x", expand=True, padx=(6, 4), pady=2)
            ctk.CTkButton(
                row,
                text="X",
                width=24,
                height=24,
                fg_color="#7f1d1d",
                hover_color="#991b1b",
                command=lambda u=friend: self.delete_friend(u),
            ).pack(side="right", padx=4, pady=2)

        if not self.selected_friend.get() or self.selected_friend.get() not in friends:
            self.select_friend(friends[0])

    def update_stats(self, stats, target_username=None):
        total_games = stats.get("total_games", 0)
        wins = stats.get("wins", 0)
        losses = stats.get("losses", 0)
        today_wins = stats.get("today_wins", 0)
        text = (
            f"Всего игр: {total_games}\n"
            f"Побед: {wins}\n"
            f"Поражений: {losses}\n"
            f"Побед за сегодня: {today_wins}"
        )

        if target_username and target_username != self.username:
            self.friend_stats_label.configure(
                text=f"{target_username}\n\n{text}",
                text_color=TEXT,
            )
        else:
            self.own_stats_label.configure(text=text, text_color=TEXT)

    def update_ranking(self, ranking):
        for widget in self.ranking_scroll.winfo_children():
            widget.destroy()

        if not ranking:
            ctk.CTkLabel(
                self.ranking_scroll,
                text="Рейтинг пока пуст",
                text_color=MUTED,
            ).pack(anchor="w", padx=12, pady=12)
            return

        for item in ranking:
            row = ctk.CTkFrame(self.ranking_scroll, fg_color="#202636", corner_radius=12)
            row.pack(fill="x", padx=10, pady=5)
            ctk.CTkLabel(
                row,
                text=f"#{item.get('rank', 0)} {item.get('username', '')}",
                text_color=TEXT,
                font=ctk.CTkFont(size=14, weight="bold"),
            ).pack(anchor="w", padx=12, pady=(10, 2))
            ctk.CTkLabel(
                row,
                text=(
                    f"Побед: {item.get('wins', 0)} | "
                    f"Игр: {item.get('total_games', 0)} | "
                    f"Win rate: {item.get('win_rate', 0.0)}%"
                ),
                text_color=MUTED,
            ).pack(anchor="w", padx=12, pady=(0, 10))

    def update_friend_requests(self, requests):
        if self.friend_requests_window is not None and self.friend_requests_window.winfo_exists():
            self.friend_requests_window.render_requests(requests)

    def update_friend_words(self, challenges):
        for widget in self.friend_words_scroll.winfo_children():
            widget.destroy()

        if not challenges:
            ctk.CTkLabel(
                self.friend_words_scroll,
                text="Слов от друзей пока нет",
                text_color=MUTED,
            ).pack(anchor="w", padx=12, pady=12)
            return

        for item in challenges:
            row = ctk.CTkFrame(self.friend_words_scroll, fg_color="#202636", corner_radius=12)
            row.pack(fill="x", padx=10, pady=5)

            sender = item.get("sender", "")
            display_word = item.get("display_word", "XXXXX")
            finished = item.get("finished", False)
            status_text = item.get("status_text", "")

            if finished:
                line = f"{sender}: {display_word} — {status_text}"
            else:
                line = f"{sender}: XXXXX"

            ctk.CTkLabel(
                row,
                text=line,
                text_color=TEXT,
                anchor="w",
                justify="left",
            ).pack(side="left", fill="x", expand=True, padx=12, pady=10)

            if not finished:
                ctk.CTkButton(
                    row,
                    text="Отгадать",
                    width=100,
                    fg_color=ACCENT,
                    command=lambda ch=item: self.open_friend_challenge_game(ch),
                ).pack(side="right", padx=12, pady=10)
