import socket
import threading
from typing import Callable, Optional, Dict, Any

from common.protocol import recv_packet, send_packet
from client.packet_builder import (
    build_hello_packet,
    build_register_packet,
    build_login_packet,
    build_start_game_packet,
    build_guess_packet,
    build_surrender_packet,
    build_add_friend_packet,
    build_list_friends_packet,
    build_get_stats_packet,
    build_get_ranking_packet,
    build_list_friend_requests_packet,
    build_respond_friend_request_packet,
    build_delete_friend_packet,
    build_create_friend_word_packet,
    build_list_friend_words_packet,
    build_create_duel_invite_packet,
    build_respond_duel_invite_packet,
    build_duel_guess_packet,
    build_duel_surrender_packet,
)


class NetworkClient:
    def __init__(self, on_packet: Optional[Callable[[Dict[str, Any]], None]] = None):
        self.sock: Optional[socket.socket] = None
        self.receiver_thread: Optional[threading.Thread] = None
        self.running = False
        self.on_packet = on_packet

    def set_packet_handler(self, handler: Callable[[Dict[str, Any]], None]) -> None:
        self.on_packet = handler

    def connect(self, host: str, port: int) -> None:
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.sock.connect((host, port))
        self.running = True
        self.receiver_thread = threading.Thread(target=self._recv_loop, daemon=True)
        self.receiver_thread.start()
        self.send(*build_hello_packet())

    def disconnect(self) -> None:
        sock = self.sock
        if sock is None:
            self.running = False
            return

        # Let the receive loop drain any already queued packets before the socket
        # is actually closed. That keeps the shutdown orderly and avoids an
        # abortive close on the wire.
        try:
            sock.shutdown(socket.SHUT_RDWR)
        except Exception:
            pass

        if self.receiver_thread and self.receiver_thread.is_alive():
            current = threading.current_thread()
            if self.receiver_thread is not current:
                self.receiver_thread.join(timeout=1.0)

        try:
            sock.close()
        finally:
            self.sock = None
            self.running = False

    def send(self, packet_type: int, payload: Dict[str, Any]) -> None:
        if not self.sock:
            raise RuntimeError("Клиент не подключён")
        send_packet(self.sock, packet_type, payload)

    def register(self, username: str, password: str) -> None:
        self.send(*build_register_packet(username, password))

    def login(self, username: str, password: str) -> None:
        self.send(*build_login_packet(username, password))

    def start_game(self) -> None:
        self.send(*build_start_game_packet())

    def guess(self, guess_word: str, challenge_id: Optional[int] = None) -> None:
        self.send(*build_guess_packet(guess_word, challenge_id=challenge_id))

    def surrender(self, challenge_id: Optional[int] = None) -> None:
        self.send(*build_surrender_packet(challenge_id=challenge_id))

    def add_friend(self, friend_username: str) -> None:
        self.send(*build_add_friend_packet(friend_username))

    def list_friends(self) -> None:
        self.send(*build_list_friends_packet())

    def get_stats(self, target_username: Optional[str] = None) -> None:
        self.send(*build_get_stats_packet(target_username))

    def get_ranking(self) -> None:
        self.send(*build_get_ranking_packet())

    def list_friend_requests(self) -> None:
        self.send(*build_list_friend_requests_packet())

    def respond_friend_request(self, request_id: int, accept: bool) -> None:
        self.send(*build_respond_friend_request_packet(request_id, accept))

    def delete_friend(self, friend_username: str) -> None:
        self.send(*build_delete_friend_packet(friend_username))

    def create_friend_word(self, friend_username: str, target_word: str) -> None:
        self.send(*build_create_friend_word_packet(friend_username, target_word))

    def list_friend_words(self) -> None:
        self.send(*build_list_friend_words_packet())

    def create_duel_invite(self, friend_username: str) -> None:
        self.send(*build_create_duel_invite_packet(friend_username))

    def respond_duel_invite(self, invite_id: int, accept: bool) -> None:
        self.send(*build_respond_duel_invite_packet(invite_id, accept))

    def duel_guess(self, duel_id: int, guess_word: str) -> None:
        self.send(*build_duel_guess_packet(duel_id, guess_word))

    def duel_surrender(self, duel_id: int) -> None:
        self.send(*build_duel_surrender_packet(duel_id))

    def _recv_loop(self) -> None:
        try:
            while self.sock is not None:
                packet = recv_packet(self.sock)
                if packet is None:
                    break
                if self.on_packet:
                    try:
                        self.on_packet(packet)
                    except Exception as callback_error:
                        print("[CLIENT] Packet handler error:", callback_error)
        except (ConnectionResetError, BrokenPipeError):
            pass
        except OSError:
            pass
        except Exception as e:
            print(f"[CLIENT] Error: {e}")
        finally:
            self.running = False
            sock = self.sock
            self.sock = None
            if sock is not None:
                try:
                    sock.close()
                except Exception:
                    pass
