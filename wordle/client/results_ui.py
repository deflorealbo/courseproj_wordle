import customtkinter as ctk


BG = "#0f1115"
CARD = "#151922"
TEXT = "#f2f2f2"
MUTED = "#b8bcc8"
GREEN = "#6BAA64"
RED = "#8b3a3a"
BLUE = "#2563eb"


class ResultsUI(ctk.CTkToplevel):
    def __init__(
        self,
        master,
        *,
        title: str,
        subtitle: str,
        target_word: str,
        stats: dict,
        on_exit,
        on_restart,
        restart_text: str = "Заново",
    ):
        super().__init__(master)

        self.on_exit = on_exit
        self.on_restart = on_restart
        self.restart_text = restart_text
        self._closed = False

        self.title("Результат игры")
        self.geometry("520x360")
        self.resizable(False, False)
        self.configure(fg_color=BG)
        self.transient(master)
        self.protocol("WM_DELETE_WINDOW", self._exit)
        self.grab_set()

        try:
            master.update_idletasks()
            mx = master.winfo_rootx()
            my = master.winfo_rooty()
            mw = master.winfo_width()
            mh = master.winfo_height()
            x = mx + max(0, (mw - 520) // 2)
            y = my + max(0, (mh - 360) // 2)
            self.geometry(f"520x360+{x}+{y}")
        except Exception:
            pass

        self._build_ui(title, subtitle, target_word, stats)
        self.lift()
        self.focus_force()

    def _build_ui(self, title: str, subtitle: str, target_word: str, stats: dict):
        card = ctk.CTkFrame(
            self,
            fg_color=CARD,
            corner_radius=20,
            border_width=1,
            border_color="#2b3140",
        )
        card.pack(fill="both", expand=True, padx=16, pady=16)

        ctk.CTkLabel(
            card,
            text=title,
            text_color=TEXT,
            font=ctk.CTkFont(size=24, weight="bold"),
        ).pack(pady=(20, 6))

        ctk.CTkLabel(
            card,
            text=subtitle,
            text_color=MUTED,
            font=ctk.CTkFont(size=14),
        ).pack(pady=(0, 12))

        word_text = target_word or "—"
        ctk.CTkLabel(
            card,
            text=f"Загаданное слово: {word_text}",
            text_color=TEXT,
            font=ctk.CTkFont(size=16, weight="bold"),
        ).pack(pady=(0, 14))

        total_games = stats.get("total_games", 0)
        wins = stats.get("wins", 0)
        losses = stats.get("losses", 0)
        today_wins = stats.get("today_wins", 0)

        stats_box = ctk.CTkFrame(
            card,
            fg_color="#10131a",
            corner_radius=16,
            border_width=1,
            border_color="#2b3140",
        )
        stats_box.pack(fill="x", padx=24, pady=(0, 16))

        stats_text = (
            f"Всего игр: {total_games}\n"
            f"Побед: {wins}\n"
            f"Поражений: {losses}\n"
            f"Побед за сегодня: {today_wins}"
        )

        ctk.CTkLabel(
            stats_box,
            text=stats_text,
            text_color=TEXT,
            justify="left",
            font=ctk.CTkFont(size=13),
        ).pack(padx=18, pady=14, anchor="w")

        buttons = ctk.CTkFrame(card, fg_color="transparent")
        buttons.pack(pady=(0, 8))

        ctk.CTkButton(
            buttons,
            text="Выйти",
            width=150,
            height=38,
            fg_color=RED,
            hover_color="#a04545",
            command=self._exit,
        ).grid(row=0, column=0, padx=10)

        ctk.CTkButton(
            buttons,
            text=self.restart_text,
            width=150,
            height=38,
            fg_color=BLUE,
            hover_color="#1d4ed8",
            command=self._restart,
        ).grid(row=0, column=1, padx=10)

    def _exit(self):
        if self._closed:
            return
        self._closed = True
        self.destroy()
        if self.on_exit:
            self.on_exit()

    def _restart(self):
        if self._closed:
            return
        self._closed = True
        self.destroy()
        if self.on_restart:
            self.on_restart()
