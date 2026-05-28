import tkinter as tk
from tkinter import messagebox

import customtkinter as ctk

from common.protocol import RESP_OK


BG = "#0f1115"
CARD = "#151922"
TEXT = "#f2f2f2"
MUTED = "#b8bcc8"


class AuthUI(ctk.CTkFrame):
    def __init__(self, root, client, on_authenticated):
        super().__init__(root, fg_color=BG)
        self.root = root
        self.client = client
        self.on_authenticated = on_authenticated

        self.root.title("Wordle Network — Вход")
        self.root.geometry("460x700")
        self.root.resizable(False, False)

        self._build_ui()
        self.pack(fill="both", expand=True)

    def _build_ui(self):
        wrapper = ctk.CTkFrame(self, fg_color=BG)
        wrapper.pack(fill="both", expand=True, padx=24, pady=24)

        title = ctk.CTkLabel(
            wrapper,
            text="Wordle Network",
            text_color=TEXT,
            font=ctk.CTkFont(size=26, weight="bold"),
        )
        title.pack(pady=(10, 18))

        card = ctk.CTkFrame(wrapper, fg_color=CARD, corner_radius=18)
        card.pack(fill="x", padx=6, pady=6)

        ctk.CTkLabel(card, text="IP сервера", text_color=MUTED).pack(anchor="w", padx=18, pady=(18, 4))
        self.ip_entry = ctk.CTkEntry(card, width=320, placeholder_text="127.0.0.1")
        self.ip_entry.insert(0, "127.0.0.1")
        self.ip_entry.pack(padx=18, pady=(0, 10))

        ctk.CTkLabel(card, text="Порт", text_color=MUTED).pack(anchor="w", padx=18, pady=(0, 4))
        self.port_entry = ctk.CTkEntry(card, width=320)
        self.port_entry.insert(0, "5001")
        self.port_entry.pack(padx=18, pady=(0, 10))

        ctk.CTkLabel(card, text="Логин", text_color=MUTED).pack(anchor="w", padx=18, pady=(0, 4))
        self.username_entry = ctk.CTkEntry(card, width=320)
        self.username_entry.pack(padx=18, pady=(0, 10))

        ctk.CTkLabel(card, text="Пароль", text_color=MUTED).pack(anchor="w", padx=18, pady=(0, 4))
        self.password_entry = ctk.CTkEntry(card, width=320, show="*")
        self.password_entry.pack(padx=18, pady=(0, 14))

        btn_row = ctk.CTkFrame(card, fg_color="transparent")
        btn_row.pack(fill="x", padx=18, pady=(0, 18))

        self.connect_btn = ctk.CTkButton(btn_row, text="Подключиться", command=self.connect_to_server)
        self.connect_btn.pack(fill="x", pady=(0, 8))

        self.register_btn = ctk.CTkButton(btn_row, text="Зарегистрироваться", command=self.register)
        self.register_btn.pack(fill="x", pady=(0, 8))

        self.login_btn = ctk.CTkButton(btn_row, text="Войти", command=self.login)
        self.login_btn.pack(fill="x")

        self.status_label = ctk.CTkLabel(
            wrapper,
            text="Нет подключения",
            text_color="#ff8a80",
            font=ctk.CTkFont(size=12),
        )
        self.status_label.pack(pady=(14, 0))

    def connect_to_server(self):
        try:
            ip = self.ip_entry.get().strip()
            port = int(self.port_entry.get().strip())
            self.client.connect(ip, port)
            self.status_label.configure(text="Подключение установлено", text_color="#7CFF9B")
        except Exception as e:
            messagebox.showerror("Ошибка подключения", str(e))

    def register(self):
        if not self.client.sock:
            messagebox.showwarning("Внимание", "Сначала подключись к серверу")
            return

        self.client.register(
            self.username_entry.get().strip(),
            self.password_entry.get().strip(),
        )

    def login(self):
        if not self.client.sock:
            messagebox.showwarning("Внимание", "Сначала подключись к серверу")
            return

        self.client.login(
            self.username_entry.get().strip(),
            self.password_entry.get().strip(),
        )

    def handle_packet(self, packet):
        self.root.after(0, self._handle_packet_ui, packet)

    def _handle_packet_ui(self, packet):
        payload = packet.get("payload", {})
        status = payload.get("status")
        message = payload.get("message", "")
        command = payload.get("command")

        if status == RESP_OK and command == "LOGIN":
            username = payload.get("username")
            self.root.after(0, self.on_authenticated, username)
            return

        if status == RESP_OK and command == "REGISTER":
            messagebox.showinfo("Регистрация", message)
            return

        if command == "ACK":
            return

        messagebox.showerror("Ошибка", message)