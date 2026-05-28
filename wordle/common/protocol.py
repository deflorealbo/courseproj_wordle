import json
import socket
import struct
import time
from typing import Any, Dict, Optional

PACKET_ALIVE = 1
PACKET_COMMAND = 2
PACKET_DATA = 3
PACKET_SERVICE = 4

CMD_HELLO = "HELLO"
CMD_ACK = "ACK"
CMD_REGISTER = "REGISTER"
CMD_LOGIN = "LOGIN"
CMD_START_GAME = "START_GAME"
CMD_GUESS = "GUESS"
CMD_SURRENDER = "SURRENDER"
CMD_GET_STATS = "GET_STATS"
CMD_GET_RANKING = "GET_RANKING"
CMD_ADD_FRIEND = "ADD_FRIEND"  # legacy alias
CMD_LIST_FRIENDS = "LIST_FRIENDS"
CMD_SEND_FRIEND_REQUEST = "SEND_FRIEND_REQUEST"
CMD_LIST_FRIEND_REQUESTS = "LIST_FRIEND_REQUESTS"
CMD_RESPOND_FRIEND_REQUEST = "RESPOND_FRIEND_REQUEST"
CMD_DELETE_FRIEND = "DELETE_FRIEND"
CMD_CREATE_FRIEND_WORD = "CREATE_FRIEND_WORD"
CMD_LIST_FRIEND_WORDS = "LIST_FRIEND_WORDS"

# Multiplayer duel / invite flow
CMD_CREATE_DUEL_INVITE = "CREATE_DUEL_INVITE"
CMD_RESPOND_DUEL_INVITE = "RESPOND_DUEL_INVITE"
CMD_DUEL_INVITE = "DUEL_INVITE"
CMD_DUEL_INVITE_ACCEPTED = "DUEL_INVITE_ACCEPTED"
CMD_DUEL_INVITE_REJECTED = "DUEL_INVITE_REJECTED"
CMD_DUEL_INVITE_TIMEOUT = "DUEL_INVITE_TIMEOUT"
CMD_DUEL_STARTED = "DUEL_STARTED"
CMD_DUEL_STATE = "DUEL_STATE"
CMD_DUEL_FINISHED = "DUEL_FINISHED"
CMD_DUEL_GUESS = "DUEL_GUESS"
CMD_DUEL_SURRENDER = "DUEL_SURRENDER"

RESP_OK = "OK"
RESP_ERROR = "ERROR"


def build_packet(packet_type: int, payload: Dict[str, Any]) -> bytes:
    envelope = {
        "type": packet_type,
        "timestamp": time.time(),
        "payload": payload,
    }
    raw = json.dumps(envelope, ensure_ascii=False).encode("utf-8")
    return struct.pack("!I", len(raw)) + raw


def send_packet(sock: socket.socket, packet_type: int, payload: Dict[str, Any]) -> None:
    sock.sendall(build_packet(packet_type, payload))


def recv_exact(sock: socket.socket, size: int) -> Optional[bytes]:
    data = bytearray()
    while len(data) < size:
        chunk = sock.recv(size - len(data))
        if not chunk:
            return None
        data.extend(chunk)
    return bytes(data)


def recv_packet(sock: socket.socket) -> Optional[Dict[str, Any]]:
    header = recv_exact(sock, 4)
    if header is None:
        return None
    (length,) = struct.unpack("!I", header)
    body = recv_exact(sock, length)
    if body is None:
        return None
    return json.loads(body.decode("utf-8"))


def graceful_close(sock: Optional[socket.socket]) -> None:
    """Best-effort orderly close of a TCP socket.

    The goal is to let the peer observe a normal FIN-based shutdown instead of
    an abortive close. Any errors during shutdown/close are ignored because the
    socket may already be half-closed or gone.
    """
    if sock is None:
        return

    try:
        sock.shutdown(socket.SHUT_RDWR)
    except OSError:
        pass
    except Exception:
        pass

    try:
        sock.close()
    except OSError:
        pass
    except Exception:
        pass
