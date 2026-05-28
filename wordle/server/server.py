import atexit
import signal
import socket
import sys
import threading
import time
from pathlib import Path
from typing import Tuple, Dict, Optional

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from common.protocol import (
    PACKET_COMMAND,
    PACKET_SERVICE,
    CMD_HELLO,
    CMD_ACK,
    CMD_REGISTER,
    CMD_LOGIN,
    CMD_START_GAME,
    CMD_GUESS,
    CMD_SURRENDER,
    CMD_ADD_FRIEND,
    CMD_LIST_FRIENDS,
    CMD_GET_STATS,
    CMD_GET_RANKING,
    CMD_SEND_FRIEND_REQUEST,
    CMD_LIST_FRIEND_REQUESTS,
    CMD_RESPOND_FRIEND_REQUEST,
    CMD_DELETE_FRIEND,
    CMD_CREATE_FRIEND_WORD,
    CMD_LIST_FRIEND_WORDS,
    CMD_CREATE_DUEL_INVITE,
    CMD_RESPOND_DUEL_INVITE,
    CMD_DUEL_INVITE,
    CMD_DUEL_INVITE_REJECTED,
    CMD_DUEL_INVITE_TIMEOUT,
    CMD_DUEL_STARTED,
    CMD_DUEL_STATE,
    CMD_DUEL_FINISHED,
    CMD_DUEL_GUESS,
    CMD_DUEL_SURRENDER,
    RESP_OK,
    RESP_ERROR,
    recv_packet,
    send_packet,
    graceful_close,
)
from server.auth_manager import AuthManager
from server.database import UserDatabase
from server.friend_manager import FriendManager
from server.friend_challenge_manager import FriendChallengeManager
from server.game_manager import GameManager
from server.friend_duel_manager import DuelManager


class WordleServer:
    def __init__(self, host: str = "0.0.0.0", port: int = 5000):
        self.host = host
        self.port = port
        self.server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)

        self.database = UserDatabase()
        self.auth_manager = AuthManager(self.database)
        self.friend_manager = FriendManager(self.database)
        self.game_manager = GameManager(self.database)

        self.duel_manager = DuelManager(
            self.database,
            self.game_manager.word_list,
            self._send_push,
            self._is_online,
        )

        self.friend_challenge_manager = FriendChallengeManager(
            self.database,
            self.game_manager.word_list,
        )

        self._clients_lock = threading.RLock()
        self._clients: Dict[str, socket.socket] = {}
        self._socket_to_user: Dict[int, str] = {}
        self._stop_event = threading.Event()
        self._shutdown_handlers_installed = False
        self._client_threads: set[threading.Thread] = set()
        self._sweeper_thread = threading.Thread(target=self._invite_sweeper_loop, daemon=True)

    def _redact_packet(self, packet: dict) -> dict:
        safe = dict(packet)
        payload = dict(safe.get("payload", {}))
        if "password" in payload:
            payload["password"] = "***"
        safe["payload"] = payload
        return safe

    def _register_online_user(self, username: str, client_sock: socket.socket) -> None:
        with self._clients_lock:
            old = self._clients.get(username)
            if old is not None and old is not client_sock:
                graceful_close(old)
            self._clients[username] = client_sock
            self._socket_to_user[client_sock.fileno()] = username

    def _unregister_socket(self, client_sock: socket.socket) -> None:
        with self._clients_lock:
            username = self._socket_to_user.pop(client_sock.fileno(), None)
            if username and self._clients.get(username) is client_sock:
                self._clients.pop(username, None)

    def _register_client_thread(self, thread: threading.Thread) -> None:
        with self._clients_lock:
            self._client_threads.add(thread)

    def _unregister_client_thread(self, thread: threading.Thread) -> None:
        with self._clients_lock:
            self._client_threads.discard(thread)

    def _get_client_socket(self, username: str) -> Optional[socket.socket]:
        with self._clients_lock:
            sock = self._clients.get(username)
            if sock is None:
                return None
            try:
                if sock.fileno() < 0:
                    return None
            except Exception:
                return None
            return sock

    def _is_online(self, username: str) -> bool:
        return self._get_client_socket(username) is not None

    def _close_all_clients(self) -> None:
        with self._clients_lock:
            sockets = list({sock for sock in self._clients.values() if sock is not None})
            self._clients.clear()
            self._socket_to_user.clear()

        for sock in sockets:
            graceful_close(sock)

    def _join_client_threads(self, timeout: float = 2.0) -> None:
        with self._clients_lock:
            threads = [t for t in self._client_threads if t.is_alive()]
        current = threading.current_thread()
        deadline = time.time() + timeout
        for thread in threads:
            if thread is current:
                continue
            remaining = deadline - time.time()
            if remaining <= 0:
                break
            thread.join(timeout=remaining)

    def stop(self) -> None:
        if self._stop_event.is_set():
            return

        self._stop_event.set()
        self._close_all_clients()
        graceful_close(self.server_socket)
        self._join_client_threads()

    def _install_shutdown_handlers(self) -> None:
        if self._shutdown_handlers_installed:
            return
        if threading.current_thread() is not threading.main_thread():
            return

        def _handler(signum, frame):  # noqa: ARG001
            try:
                print(f"\n[SERVER] Shutdown signal received: {signum}")
            except Exception:
                pass
            self.stop()

        for sig in (signal.SIGINT, signal.SIGTERM):
            try:
                signal.signal(sig, _handler)
            except Exception:
                pass

        try:
            atexit.register(self.stop)
        except Exception:
            pass

        self._shutdown_handlers_installed = True

    def _send_push(self, username: str, command: str, **payload) -> bool:
        sock = self._get_client_socket(username)
        if sock is None:
            return False
        try:
            send_packet(sock, PACKET_SERVICE, {"command": command, **payload})
            return True
        except Exception:
            return False

    def start(self) -> None:
        self._install_shutdown_handlers()
        self.server_socket.bind((self.host, self.port))
        self.server_socket.listen(5)
        self.server_socket.settimeout(1.0)
        self._sweeper_thread.start()
        print(f"[SERVER] Listening on {self.host}:{self.port}")
        try:
            while not self._stop_event.is_set():
                try:
                    client_sock, addr = self.server_socket.accept()
                except socket.timeout:
                    continue
                except OSError:
                    if self._stop_event.is_set():
                        break
                    raise

                print(f"[SERVER] New client connected: {addr[0]}:{addr[1]}")
                thread = threading.Thread(target=self.handle_client, args=(client_sock, addr))
                self._register_client_thread(thread)
                thread.start()
        except KeyboardInterrupt:
            print("\n[SERVER] Stopping...")
        finally:
            self.stop()

    def _invite_sweeper_loop(self) -> None:
        while not self._stop_event.is_set():
            try:
                expired = self.duel_manager.expire_pending_invites()
                for invite in expired:
                    sender = invite.get("sender")
                    receiver = invite.get("receiver")
                    if sender:
                        self._send_push(
                            sender,
                            CMD_DUEL_INVITE_TIMEOUT,
                            **invite,
                            message="Друг не ответил за 1 минуту",
                        )
                    if receiver:
                        self._send_push(
                            receiver,
                            CMD_DUEL_INVITE_TIMEOUT,
                            **invite,
                            message="Приглашение истекло",
                        )

                expire_friend = getattr(self.friend_challenge_manager, "expire_pending_invites", None)
                if callable(expire_friend):
                    try:
                        expire_friend()
                    except Exception:
                        pass

                time.sleep(2.0)
            except Exception:
                time.sleep(2.0)

    def send_response(self, client_sock: socket.socket, status: str, message: str, **extra) -> None:
        payload = {"status": status, "message": message, **extra}
        send_packet(client_sock, PACKET_SERVICE, payload)

    def _handle_disconnect_cleanup(self, username: Optional[str]) -> None:
        if not username:
            return
        try:
            self.duel_manager.handle_disconnect(username)
        except Exception:
            pass

        cleanup = getattr(self.friend_challenge_manager, "handle_disconnect", None)
        if callable(cleanup):
            try:
                cleanup(username)
            except Exception:
                pass

    def handle_client(self, client_sock: socket.socket, addr: Tuple[str, int]) -> None:
        authenticated_user = None
        try:
            while True:
                packet = recv_packet(client_sock)
                if packet is None:
                    print(f"[SERVER] Client disconnected: {addr[0]}:{addr[1]}")
                    break

                print(f"[SERVER] Received from {addr[0]}:{addr[1]} -> {self._redact_packet(packet)}")
                packet_type = packet.get("type")
                payload = packet.get("payload", {})
                command = payload.get("command")

                if packet_type == PACKET_COMMAND:
                    if command == CMD_REGISTER:
                        username = payload.get("username", "")
                        password = payload.get("password", "")
                        ok, msg = self.auth_manager.register(username, password)
                        self.send_response(client_sock, RESP_OK if ok else RESP_ERROR, msg, command=CMD_REGISTER)

                    elif command == CMD_LOGIN:
                        username = payload.get("username", "")
                        password = payload.get("password", "")
                        ok, msg = self.auth_manager.login(username, password)
                        if ok:
                            authenticated_user = username.strip()
                            self._register_online_user(authenticated_user, client_sock)
                            self.send_response(client_sock, RESP_OK, msg, command=CMD_LOGIN, username=authenticated_user)
                        else:
                            self.send_response(client_sock, RESP_ERROR, msg, command=CMD_LOGIN)

                    elif command == CMD_START_GAME:
                        if not authenticated_user:
                            self.send_response(client_sock, RESP_ERROR, "Сначала авторизуйся", command=CMD_START_GAME)
                            continue
                        session = self.game_manager.start_game(authenticated_user)
                        self.send_response(
                            client_sock,
                            RESP_OK,
                            "Новая игра начата",
                            command=CMD_START_GAME,
                            game_state=self.game_manager.get_public_state(authenticated_user),
                            word_length=len(session.target_word),
                        )

                    elif command == CMD_GUESS:
                        if not authenticated_user:
                            self.send_response(client_sock, RESP_ERROR, "Сначала авторизуйся", command=CMD_GUESS)
                            continue
                        guess_word = payload.get("guess", "")
                        duel_id = payload.get("duel_id")
                        challenge_id = payload.get("challenge_id")

                        if duel_id is not None:
                            ok, msg, result = self.duel_manager.guess_duel(int(duel_id), authenticated_user, guess_word)
                        elif challenge_id is not None:
                            ok, msg, result = self.friend_challenge_manager.guess(authenticated_user, int(challenge_id), guess_word)
                        else:
                            ok, msg, result = self.game_manager.guess(authenticated_user, guess_word)

                        if ok:
                            self.send_response(
                                client_sock,
                                RESP_OK,
                                msg,
                                command=CMD_GUESS,
                                result=result,
                                game_state=self.game_manager.get_public_state(authenticated_user)
                                if (duel_id is None and challenge_id is None)
                                else None,
                            )
                        else:
                            self.send_response(client_sock, RESP_ERROR, msg, command=CMD_GUESS)

                    elif command == CMD_SURRENDER:
                        if not authenticated_user:
                            self.send_response(client_sock, RESP_ERROR, "Сначала авторизуйся", command=CMD_SURRENDER)
                            continue

                        duel_id = payload.get("duel_id")
                        challenge_id = payload.get("challenge_id")

                        if duel_id is not None:
                            ok, msg, result = self.duel_manager.surrender_duel(int(duel_id), authenticated_user)
                            if ok:
                                self.send_response(client_sock, RESP_OK, msg, command=CMD_SURRENDER, result=result)
                            else:
                                self.send_response(client_sock, RESP_ERROR, msg, command=CMD_SURRENDER)
                            continue

                        if challenge_id is not None:
                            ok, msg, result = self.friend_challenge_manager.surrender(authenticated_user, int(challenge_id))
                            if ok:
                                self.send_response(client_sock, RESP_OK, msg, command=CMD_SURRENDER, result=result)
                            else:
                                self.send_response(client_sock, RESP_ERROR, msg, command=CMD_SURRENDER)
                            continue

                        ok, msg, result = self.game_manager.surrender(authenticated_user)
                        if ok:
                            self.send_response(
                                client_sock,
                                RESP_OK,
                                msg,
                                command=CMD_SURRENDER,
                                result=result,
                                game_state=self.game_manager.get_public_state(authenticated_user),
                            )
                        else:
                            self.send_response(client_sock, RESP_ERROR, msg, command=CMD_SURRENDER)

                    elif command in (CMD_SEND_FRIEND_REQUEST, CMD_ADD_FRIEND):
                        if not authenticated_user:
                            self.send_response(client_sock, RESP_ERROR, "Сначала авторизуйся", command=CMD_SEND_FRIEND_REQUEST)
                            continue
                        friend_username = payload.get("friend_username", "")
                        ok, msg = self.friend_manager.add_friend_request(authenticated_user, friend_username)
                        self.send_response(client_sock, RESP_OK if ok else RESP_ERROR, msg, command=CMD_SEND_FRIEND_REQUEST)

                    elif command == CMD_LIST_FRIENDS:
                        if not authenticated_user:
                            self.send_response(client_sock, RESP_ERROR, "Сначала авторизуйся", command=CMD_LIST_FRIENDS)
                            continue
                        ok, msg, friends = self.friend_manager.list_friends(authenticated_user)
                        self.send_response(client_sock, RESP_OK if ok else RESP_ERROR, msg, command=CMD_LIST_FRIENDS, friends=friends)

                    elif command == CMD_LIST_FRIEND_REQUESTS:
                        if not authenticated_user:
                            self.send_response(client_sock, RESP_ERROR, "Сначала авторизуйся", command=CMD_LIST_FRIEND_REQUESTS)
                            continue
                        ok, msg, requests = self.friend_manager.list_friend_requests(authenticated_user)
                        self.send_response(client_sock, RESP_OK if ok else RESP_ERROR, msg, command=CMD_LIST_FRIEND_REQUESTS, requests=requests)

                    elif command == CMD_RESPOND_FRIEND_REQUEST:
                        if not authenticated_user:
                            self.send_response(client_sock, RESP_ERROR, "Сначала авторизуйся", command=CMD_RESPOND_FRIEND_REQUEST)
                            continue
                        request_id = int(payload.get("request_id", 0))
                        accept = bool(payload.get("accept", False))
                        ok, msg, sender = self.friend_manager.respond_friend_request(request_id, authenticated_user, accept)
                        self.send_response(
                            client_sock,
                            RESP_OK if ok else RESP_ERROR,
                            msg,
                            command=CMD_RESPOND_FRIEND_REQUEST,
                            sender=sender,
                            accept=accept,
                        )

                    elif command == CMD_DELETE_FRIEND:
                        if not authenticated_user:
                            self.send_response(client_sock, RESP_ERROR, "Сначала авторизуйся", command=CMD_DELETE_FRIEND)
                            continue
                        friend_username = payload.get("friend_username", "")
                        ok, msg = self.friend_manager.delete_friend(authenticated_user, friend_username)
                        self.send_response(client_sock, RESP_OK if ok else RESP_ERROR, msg, command=CMD_DELETE_FRIEND, friend_username=friend_username)

                    elif command == CMD_CREATE_FRIEND_WORD:
                        if not authenticated_user:
                            self.send_response(client_sock, RESP_ERROR, "Сначала авторизуйся", command=CMD_CREATE_FRIEND_WORD)
                            continue
                        friend_username = payload.get("friend_username", "")
                        target_word = payload.get("target_word", "")
                        ok, msg, challenge_id = self.friend_challenge_manager.create_challenge(
                            authenticated_user,
                            friend_username,
                            target_word,
                        )
                        self.send_response(
                            client_sock,
                            RESP_OK if ok else RESP_ERROR,
                            msg,
                            command=CMD_CREATE_FRIEND_WORD,
                            challenge_id=challenge_id,
                            friend_username=friend_username,
                        )

                    elif command == CMD_LIST_FRIEND_WORDS:
                        if not authenticated_user:
                            self.send_response(client_sock, RESP_ERROR, "Сначала авторизуйся", command=CMD_LIST_FRIEND_WORDS)
                            continue
                        ok, msg, challenges = self.friend_challenge_manager.list_challenges(authenticated_user)
                        self.send_response(client_sock, RESP_OK if ok else RESP_ERROR, msg, command=CMD_LIST_FRIEND_WORDS, challenges=challenges)

                    elif command == CMD_GET_STATS:
                        if not authenticated_user:
                            self.send_response(client_sock, RESP_ERROR, "Сначала авторизуйся", command=CMD_GET_STATS)
                            continue
                        target_username = payload.get("target_username") or authenticated_user
                        if target_username != authenticated_user and not self.database.are_friends(authenticated_user, target_username):
                            self.send_response(client_sock, RESP_ERROR, "Статистика доступна только для друзей", command=CMD_GET_STATS)
                            continue
                        ok, msg, stats = self.database.get_stats(target_username)
                        self.send_response(client_sock, RESP_OK if ok else RESP_ERROR, msg, command=CMD_GET_STATS, target_username=target_username, stats=stats)

                    elif command == CMD_GET_RANKING:
                        if not authenticated_user:
                            self.send_response(client_sock, RESP_ERROR, "Сначала авторизуйся", command=CMD_GET_RANKING)
                            continue
                        ok, msg, ranking = self.database.get_friends_ranking(authenticated_user)
                        self.send_response(client_sock, RESP_OK if ok else RESP_ERROR, msg, command=CMD_GET_RANKING, ranking=ranking)

                    elif command == CMD_CREATE_DUEL_INVITE:
                        if not authenticated_user:
                            self.send_response(client_sock, RESP_ERROR, "Сначала авторизуйся", command=CMD_CREATE_DUEL_INVITE)
                            continue
                        friend_username = payload.get("friend_username", "")
                        ok, msg, invite_id = self.duel_manager.create_duel_invite(authenticated_user, friend_username)
                        if not ok or invite_id is None:
                            self.send_response(client_sock, RESP_ERROR, msg, command=CMD_CREATE_DUEL_INVITE)
                            continue

                        invite = self.duel_manager.get_invite(invite_id)
                        if not invite:
                            self.send_response(client_sock, RESP_ERROR, "Не удалось создать приглашение", command=CMD_CREATE_DUEL_INVITE)
                            continue

                        receiver = invite["receiver"]
                        if not self._send_push(receiver, CMD_DUEL_INVITE, **invite):
                            self.send_response(client_sock, RESP_ERROR, "Друг сейчас не в сети", command=CMD_CREATE_DUEL_INVITE)
                            continue

                        self.send_response(
                            client_sock,
                            RESP_OK,
                            msg,
                            command=CMD_CREATE_DUEL_INVITE,
                            invite=invite,
                        )

                    elif command == CMD_RESPOND_DUEL_INVITE:
                        if not authenticated_user:
                            self.send_response(client_sock, RESP_ERROR, "Сначала авторизуйся", command=CMD_RESPOND_DUEL_INVITE)
                            continue
                        invite_id = int(payload.get("invite_id", 0))
                        accept = bool(payload.get("accept", False))
                        ok, msg, payload_data = self.duel_manager.respond_duel_invite(invite_id, authenticated_user, accept)
                        if not ok or payload_data is None:
                            self.send_response(client_sock, RESP_ERROR, msg, command=CMD_RESPOND_DUEL_INVITE)
                            continue

                        self.send_response(
                            client_sock,
                            RESP_OK,
                            msg,
                            command=CMD_RESPOND_DUEL_INVITE,
                            invite_id=invite_id,
                            accept=accept,
                            duel_id=payload_data.get("duel_id"),
                            state=payload_data.get("state"),
                        )

                    elif command == CMD_DUEL_GUESS:
                        if not authenticated_user:
                            self.send_response(client_sock, RESP_ERROR, "Сначала авторизуйся", command=CMD_DUEL_GUESS)
                            continue
                        duel_id = int(payload.get("duel_id", 0))
                        guess = payload.get("guess", "")
                        ok, msg, result = self.duel_manager.guess_duel(duel_id, authenticated_user, guess)
                        if ok and result is not None:
                            self.send_response(client_sock, RESP_OK, msg, command=CMD_DUEL_GUESS, result=result)
                        else:
                            self.send_response(client_sock, RESP_ERROR, msg, command=CMD_DUEL_GUESS)

                    elif command == CMD_DUEL_SURRENDER:
                        if not authenticated_user:
                            self.send_response(client_sock, RESP_ERROR, "Сначала авторизуйся", command=CMD_DUEL_SURRENDER)
                            continue
                        duel_id = int(payload.get("duel_id", 0))
                        ok, msg, result = self.duel_manager.surrender_duel(duel_id, authenticated_user)
                        if ok and result is not None:
                            self.send_response(client_sock, RESP_OK, msg, command=CMD_DUEL_SURRENDER, result=result)
                        else:
                            self.send_response(client_sock, RESP_ERROR, msg, command=CMD_DUEL_SURRENDER)

                    else:
                        self.send_response(client_sock, RESP_ERROR, "Неизвестная команда", command=command)

                elif packet_type == PACKET_SERVICE and command == CMD_HELLO:
                    self.send_response(client_sock, RESP_OK, "Приветствие получено", command=CMD_ACK)
                else:
                    self.send_response(client_sock, RESP_ERROR, "Неизвестный тип пакета")

        except (ConnectionResetError, BrokenPipeError):
            print(f"[SERVER] Connection lost: {addr[0]}:{addr[1]}")
        except Exception as e:
            print(f"[SERVER] Error with {addr[0]}:{addr[1]} -> {e}")
        finally:
            self._unregister_socket(client_sock)
            self._handle_disconnect_cleanup(authenticated_user)
            graceful_close(client_sock)
            self._unregister_client_thread(threading.current_thread())


if __name__ == "__main__":
    server = WordleServer(host="0.0.0.0", port=5001)
    server.start()