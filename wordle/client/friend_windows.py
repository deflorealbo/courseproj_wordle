import tkinter as tk
from tkinter import messagebox
from typing import Any, Callable, Dict, List, Optional

import customtkinter as ctk

from .game_ui import GameUI  # compatibility alias


BG = "#0f1115"
CARD = "#151922"
TEXT = "#f2f2f2"
MUTED = "#b8bcc8"
ACCENT = "#2563eb"


class BaseToplevel(ctk.CTkToplevel):
    def __init__(self, master, title: str, geometry: str, on_close=None):
        super().__init__(master)
        self._on_close = on_close

        self.title(title)
        self.geometry(geometry)
        self.resizable(False, False)
        self.configure(fg_color=BG)
        self.transient(master)
        self.protocol("WM_DELETE_WINDOW", self.close)

        try:
            self.grab_set()
        except Exception:
            pass

    def close(self):
        if callable(self._on_close):
            try:
                self._on_close()
            except Exception:
                pass
        try:
            self.grab_release()
        except Exception:
            pass
        try:
            self.destroy()
        except Exception:
            pass


class DuelInviteWindow(BaseToplevel):
    def __init__(
        self,
        master,
        client,
        invite: Dict[str, Any],
        on_accept: Callable[[int], None],
        on_decline: Callable[[int], None],
        on_close=None,
    ):
        super().__init__(master, "Приглашение в дуэль", "420x240", on_close=on_close)
        self.client = client
        self.invite = invite or {}
        self.on_accept = on_accept
        self.on_decline = on_decline

        self.invite_id = (
            self.invite.get("invite_id")
            or self.invite.get("id")
            or self.invite.get("duel_invite_id")
        )

        self._build_ui()
        self.focus_force()

    def _build_ui(self):
        card = ctk.CTkFrame(self, fg_color=CARD, corner_radius=18)
        card.pack(fill="both", expand=True, padx=16, pady=16)

        sender = self.invite.get("sender", "Друг")
        receiver = self.invite.get("receiver", "")
        message = self.invite.get("message", "Тебя пригласили в дуэль.")

        ctk.CTkLabel(
            card,
            text="Приглашение в дуэль",
            text_color=TEXT,
            font=ctk.CTkFont(size=20, weight="bold"),
        ).pack(pady=(18, 8))

        ctk.CTkLabel(
            card,
            text=f"От: {sender}",
            text_color=TEXT,
            font=ctk.CTkFont(size=14),
        ).pack(pady=(0, 4))

        if receiver:
            ctk.CTkLabel(
                card,
                text=f"Кому: {receiver}",
                text_color=MUTED,
                font=ctk.CTkFont(size=12),
            ).pack(pady=(0, 4))

        ctk.CTkLabel(
            card,
            text=message,
            text_color=MUTED,
            wraplength=350,
            justify="center",
        ).pack(pady=(8, 14), padx=18)

        buttons = ctk.CTkFrame(card, fg_color="transparent")
        buttons.pack(pady=(0, 12))

        ctk.CTkButton(
            buttons,
            text="Принять",
            fg_color=ACCENT,
            command=self._accept,
            width=140,
        ).pack(side="left", padx=8)

        ctk.CTkButton(
            buttons,
            text="Отклонить",
            fg_color="#7f1d1d",
            hover_color="#991b1b",
            command=self._decline,
            width=140,
        ).pack(side="left", padx=8)

    def _accept(self):
        if self.invite_id is not None:
            try:
                self.on_accept(int(self.invite_id))
            except Exception as e:
                messagebox.showerror("Ошибка", str(e))
        self.close()

    def _decline(self):
        if self.invite_id is not None:
            try:
                self.on_decline(int(self.invite_id))
            except Exception as e:
                messagebox.showerror("Ошибка", str(e))
        self.close()


class FriendRequestsWindow(BaseToplevel):
    def __init__(self, master, client, on_close=None):
        super().__init__(master, "Запросы в друзья", "520x520", on_close=on_close)
        self.client = client

        self._build_ui()
        self.refresh()

    def _build_ui(self):
        wrapper = ctk.CTkFrame(self, fg_color=BG)
        wrapper.pack(fill="both", expand=True, padx=14, pady=14)

        header = ctk.CTkFrame(wrapper, fg_color="transparent")
        header.pack(fill="x", pady=(0, 10))

        ctk.CTkLabel(
            header,
            text="Запросы в друзья",
            text_color=TEXT,
            font=ctk.CTkFont(size=20, weight="bold"),
        ).pack(side="left")

        ctk.CTkButton(
            header,
            text="Обновить",
            width=110,
            command=self.refresh,
            fg_color=ACCENT,
        ).pack(side="right")

        self.scroll = ctk.CTkScrollableFrame(wrapper, fg_color=CARD, corner_radius=14)
        self.scroll.pack(fill="both", expand=True)

        self.empty_label = ctk.CTkLabel(
            self.scroll,
            text="Загрузка...",
            text_color=MUTED,
        )
        self.empty_label.pack(anchor="w", padx=12, pady=12)

    def refresh(self):
        try:
            self.client.list_friend_requests()
        except Exception as e:
            self.render_error(str(e))

    def render_error(self, text: str):
        for widget in self.scroll.winfo_children():
            widget.destroy()
        ctk.CTkLabel(self.scroll, text=text, text_color=MUTED).pack(anchor="w", padx=12, pady=12)

    def render_requests(self, requests: List[Dict[str, Any]]):
        for widget in self.scroll.winfo_children():
            widget.destroy()

        if not requests:
            ctk.CTkLabel(
                self.scroll,
                text="Новых запросов нет",
                text_color=MUTED,
            ).pack(anchor="w", padx=12, pady=12)
            return

        for req in requests:
            request_id = req.get("id")
            sender = req.get("sender", "—")

            row = ctk.CTkFrame(self.scroll, fg_color="#202636", corner_radius=12)
            row.pack(fill="x", padx=10, pady=6)

            ctk.CTkLabel(
                row,
                text=f"От: {sender}",
                text_color=TEXT,
                font=ctk.CTkFont(size=14, weight="bold"),
                anchor="w",
            ).pack(anchor="w", padx=12, pady=(10, 2))

            ctk.CTkLabel(
                row,
                text=f"ID запроса: {request_id}",
                text_color=MUTED,
                anchor="w",
            ).pack(anchor="w", padx=12, pady=(0, 8))

            buttons = ctk.CTkFrame(row, fg_color="transparent")
            buttons.pack(fill="x", padx=12, pady=(0, 10))

            ctk.CTkButton(
                buttons,
                text="Принять",
                fg_color=ACCENT,
                width=120,
                command=lambda rid=request_id: self._respond(rid, True),
            ).pack(side="left", padx=(0, 8))

            ctk.CTkButton(
                buttons,
                text="Отклонить",
                fg_color="#7f1d1d",
                hover_color="#991b1b",
                width=120,
                command=lambda rid=request_id: self._respond(rid, False),
            ).pack(side="left")

    def _respond(self, request_id: int, accept: bool):
        try:
            self.client.respond_friend_request(request_id, accept)
        except Exception as e:
            messagebox.showerror("Ошибка", str(e))


class CreateFriendWordWindow(BaseToplevel):
    def __init__(self, master, client, friend_username: str, on_close=None):
        super().__init__(master, "Загадать слово другу", "420x280", on_close=on_close)
        self.client = client
        self.friend_username = friend_username.strip()

        self._build_ui()

    def _build_ui(self):
        card = ctk.CTkFrame(self, fg_color=CARD, corner_radius=18)
        card.pack(fill="both", expand=True, padx=16, pady=16)

        ctk.CTkLabel(
            card,
            text="Загадать слово",
            text_color=TEXT,
            font=ctk.CTkFont(size=20, weight="bold"),
        ).pack(pady=(18, 6))

        ctk.CTkLabel(
            card,
            text=f"Для друга: {self.friend_username}",
            text_color=MUTED,
        ).pack(pady=(0, 12))

        self.word_entry = ctk.CTkEntry(card, placeholder_text="Слово из 5 букв")
        self.word_entry.pack(fill="x", padx=20, pady=(0, 14))
        self.word_entry.focus_force()

        ctk.CTkButton(
            card,
            text="Отправить",
            fg_color=ACCENT,
            command=self._submit,
        ).pack(fill="x", padx=20, pady=(0, 8))

        ctk.CTkButton(
            card,
            text="Закрыть",
            command=self.close,
        ).pack(fill="x", padx=20)

    def _submit(self):
        word = self.word_entry.get().strip().upper()
        if len(word) != 5 or not word.isalpha():
            messagebox.showwarning("Ошибка", "Слово должно состоять ровно из 5 букв.")
            return

        try:
            self.client.create_friend_word(self.friend_username, word)
            self.close()
        except Exception as e:
            messagebox.showerror("Ошибка", str(e))


class PlayWithFriendWindow(BaseToplevel):
    def __init__(
        self,
        master,
        client,
        friends: List[str],
        on_invite: Callable[[str], None],
        on_close=None,
    ):
        super().__init__(master, "Играть с другом", "460x420", on_close=on_close)
        self.client = client
        self.friends = list(friends or [])
        self.on_invite = on_invite

        self.selected_friend = tk.StringVar(value=self.friends[0] if self.friends else "")
        self._build_ui()

    def _build_ui(self):
        card = ctk.CTkFrame(self, fg_color=CARD, corner_radius=18)
        card.pack(fill="both", expand=True, padx=16, pady=16)

        ctk.CTkLabel(
            card,
            text="Играть с другом",
            text_color=TEXT,
            font=ctk.CTkFont(size=20, weight="bold"),
        ).pack(pady=(18, 8))

        if not self.friends:
            ctk.CTkLabel(
                card,
                text="Список друзей пуст",
                text_color=MUTED,
            ).pack(pady=(20, 10))
            ctk.CTkButton(card, text="Закрыть", command=self.close).pack(fill="x", padx=20, pady=(12, 0))
            return

        ctk.CTkLabel(
            card,
            text="Выбери друга и отправь приглашение",
            text_color=MUTED,
        ).pack(pady=(0, 10))

        self.friend_menu = ctk.CTkOptionMenu(card, values=self.friends, variable=self.selected_friend)
        self.friend_menu.pack(fill="x", padx=20, pady=(0, 14))

        ctk.CTkButton(
            card,
            text="Отправить приглашение",
            fg_color=ACCENT,
            command=self._invite,
        ).pack(fill="x", padx=20, pady=(0, 8))

        ctk.CTkButton(
            card,
            text="Закрыть",
            command=self.close,
        ).pack(fill="x", padx=20)

    def _invite(self):
        friend = self.selected_friend.get().strip()
        if not friend:
            messagebox.showwarning("Ошибка", "Выбери друга.")
            return
        try:
            self.on_invite(friend)
        except Exception as e:
            messagebox.showerror("Ошибка", str(e))


__all__ = [
    "GameUI",
    "DuelInviteWindow",
    "FriendRequestsWindow",
    "CreateFriendWordWindow",
    "PlayWithFriendWindow",
]