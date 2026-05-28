import sys
from pathlib import Path
from queue import Queue, Empty

import customtkinter as ctk

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from client.network_client import NetworkClient
from client.auth_ui import AuthUI
from client.ui import MainUI
from client.game_ui import GameUI
from client.friend_windows import DuelInviteWindow
from common import protocol as proto

RESP_OK = proto.RESP_OK
RESP_ERROR = proto.RESP_ERROR
CMD_GUESS = proto.CMD_GUESS
CMD_SURRENDER = proto.CMD_SURRENDER
CMD_DUEL_GUESS = proto.CMD_DUEL_GUESS
CMD_DUEL_SURRENDER = proto.CMD_DUEL_SURRENDER
CMD_START_GAME = proto.CMD_START_GAME
CMD_CREATE_DUEL_INVITE = proto.CMD_CREATE_DUEL_INVITE
CMD_DUEL_INVITE = proto.CMD_DUEL_INVITE
CMD_DUEL_STARTED = getattr(proto, "CMD_DUEL_STARTED", getattr(proto, "CMD_DUEL_START", "DUEL_START"))
CMD_DUEL_START = getattr(proto, "CMD_DUEL_START", CMD_DUEL_STARTED)
CMD_DUEL_STATE = proto.CMD_DUEL_STATE
CMD_DUEL_FINISHED = proto.CMD_DUEL_FINISHED
CMD_DUEL_INVITE_REJECTED = proto.CMD_DUEL_INVITE_REJECTED
CMD_DUEL_INVITE_TIMEOUT = proto.CMD_DUEL_INVITE_TIMEOUT


def main():
    ctk.set_appearance_mode("dark")
    ctk.set_default_color_theme("blue")

    root = ctk.CTk()
    current_main = {"obj": None}
    current_game = {"obj": None}
    current_auth = {"obj": None}
    current_invite = {"obj": None}

    packet_queue: Queue = Queue()
    client = NetworkClient(on_packet=lambda packet: packet_queue.put(packet))

    def close_invite_window():
        if current_invite["obj"] is not None and current_invite["obj"].winfo_exists():
            try:
                current_invite["obj"].destroy()
            except Exception:
                pass
        current_invite["obj"] = None

    def on_game_closed():
        current_game["obj"] = None
        if current_main["obj"] is not None:
            current_main["obj"].refresh_stats()
            current_main["obj"].refresh_ranking()
            current_main["obj"].refresh_friend_words()

    def open_game(word_length=5, max_attempts=6, game_state=None, mode="normal", challenge=None):
        if current_game["obj"] is not None and current_game["obj"].winfo_exists():
            try:
                current_game["obj"].destroy()
            except Exception:
                pass

        game = GameUI(
            root,
            client,
            word_length=word_length,
            max_attempts=max_attempts,
            on_close=on_game_closed,
            mode=mode,
            challenge=challenge,
            initial_state=game_state,
        )
        current_game["obj"] = game
        return game

    def open_main(username):
        if current_auth["obj"] is not None:
            try:
                current_auth["obj"].destroy()
            except Exception:
                pass
            current_auth["obj"] = None

        if current_main["obj"] is not None:
            try:
                current_main["obj"].destroy()
            except Exception:
                pass

        client.username = username
        current_main["obj"] = MainUI(
            root,
            client,
            username,
            on_start_game=open_game,
        )
        current_main["obj"].refresh_stats()
        current_main["obj"].refresh_ranking()
        current_main["obj"].refresh_friends()
        current_main["obj"].refresh_friend_words()

    def _extract_duel_state(payload: dict):
        if not isinstance(payload, dict):
            return payload
        return payload.get("state") or payload.get("duel_state") or payload.get("result") or payload

    def _open_duel_game(state: dict):
        # Duel should use the same GameUI as the normal game.
        duel_state = _extract_duel_state(state)
        open_game(
            word_length=duel_state.get("word_length", 5) if isinstance(duel_state, dict) else 5,
            game_state=duel_state,
            mode="duel",
            challenge=duel_state,
            max_attempts=6,
        )

    def process_packet(packet):
        payload = packet.get("payload") or {}
        command = payload.get("command")

        if command in (CMD_GUESS, CMD_SURRENDER, CMD_DUEL_GUESS, CMD_DUEL_SURRENDER):
            if current_game["obj"] is not None and current_game["obj"].winfo_exists():
                try:
                    current_game["obj"].handle_server_response(payload)
                except Exception as e:
                    print("[UI] Game handler error:", e)
            elif command in (CMD_DUEL_GUESS, CMD_DUEL_SURRENDER):
                duel_state = _extract_duel_state(payload)
                _open_duel_game(duel_state)

            if current_main["obj"] is not None and command in (CMD_GUESS, CMD_SURRENDER):
                current_main["obj"].refresh_friend_words()
            return

        if command == CMD_CREATE_DUEL_INVITE:
            if current_main["obj"] is not None:
                current_main["obj"].handle_packet(packet)
            return

        if command == CMD_DUEL_INVITE:
            close_invite_window()
            current_invite["obj"] = DuelInviteWindow(
                root,
                client,
                invite=payload,
                on_accept=lambda invite_id: client.respond_duel_invite(invite_id, True),
                on_decline=lambda invite_id: client.respond_duel_invite(invite_id, False),
                on_close=close_invite_window,
            )
            return

        if command in (CMD_DUEL_STARTED, CMD_DUEL_START):
            close_invite_window()
            if current_main["obj"] is not None:
                current_main["obj"].set_duel_status("Дуэль началась")
            _open_duel_game(payload)
            return

        if command == CMD_DUEL_STATE:
            duel_state = _extract_duel_state(payload)
            if current_game["obj"] is not None and current_game["obj"].winfo_exists():
                try:
                    current_game["obj"].handle_server_response(payload)
                except Exception as e:
                    print("[UI] Duel state handler error:", e)
            else:
                _open_duel_game(duel_state)
            return

        if command == CMD_DUEL_FINISHED:
            duel_state = _extract_duel_state(payload)
            if current_game["obj"] is not None and current_game["obj"].winfo_exists():
                try:
                    current_game["obj"].handle_server_response(payload)
                except Exception as e:
                    print("[UI] Duel finish handler error:", e)
            else:
                _open_duel_game(duel_state)
            return

        if command == CMD_DUEL_INVITE_REJECTED:
            if current_main["obj"] is not None:
                current_main["obj"].set_duel_status(
                    payload.get("message", "Друг не хочет присоединяться. Попробуй пригласить другого друга.")
                )
            close_invite_window()
            return

        if command == CMD_DUEL_INVITE_TIMEOUT:
            if current_main["obj"] is not None:
                current_main["obj"].set_duel_status(
                    payload.get("message", "Время ожидания ответа истекло. Попробуй пригласить другого друга.")
                )
            close_invite_window()
            return

        if command == CMD_START_GAME:
            if current_main["obj"] is not None:
                try:
                    current_main["obj"].handle_packet(packet)
                except Exception as e:
                    print("[UI] Main handler error:", e)
            return

        if current_auth["obj"] is not None:
            try:
                current_auth["obj"].handle_packet(packet)
            except Exception as e:
                print("[UI] Auth handler error:", e)

        if current_main["obj"] is not None:
            try:
                current_main["obj"].handle_packet(packet)
            except Exception as e:
                print("[UI] Main handler error:", e)

    def poll_packets():
        try:
            while True:
                packet = packet_queue.get_nowait()
                process_packet(packet)
        except Empty:
            pass
        root.after(30, poll_packets)

    def shutdown_app():
        close_invite_window()

        if current_game["obj"] is not None and current_game["obj"].winfo_exists():
            try:
                current_game["obj"].destroy()
            except Exception:
                pass
            current_game["obj"] = None

        if current_main["obj"] is not None and current_main["obj"].winfo_exists():
            try:
                current_main["obj"].destroy()
            except Exception:
                pass
            current_main["obj"] = None

        if current_auth["obj"] is not None and current_auth["obj"].winfo_exists():
            try:
                current_auth["obj"].destroy()
            except Exception:
                pass
            current_auth["obj"] = None

        try:
            client.disconnect()
        except Exception:
            pass

        try:
            root.destroy()
        except Exception:
            pass

    root.protocol("WM_DELETE_WINDOW", shutdown_app)

    current_auth["obj"] = AuthUI(
        root,
        client,
        on_authenticated=open_main,
    )
    root.after(30, poll_packets)
    root.mainloop()


if __name__ == "__main__":
    main()
