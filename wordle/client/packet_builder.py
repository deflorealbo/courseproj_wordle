from typing import Optional

from common.protocol import (
    PACKET_COMMAND,
    PACKET_SERVICE,
    CMD_HELLO,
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
    CMD_DUEL_GUESS,
    CMD_DUEL_SURRENDER,
)


def build_hello_packet():
    return PACKET_SERVICE, {
        "command": CMD_HELLO,
        "message": "Клиент подключился",
    }


def build_register_packet(username: str, password: str):
    return PACKET_COMMAND, {
        "command": CMD_REGISTER,
        "username": username,
        "password": password,
    }


def build_login_packet(username: str, password: str):
    return PACKET_COMMAND, {
        "command": CMD_LOGIN,
        "username": username,
        "password": password,
    }


def build_start_game_packet():
    return PACKET_COMMAND, {"command": CMD_START_GAME}


def build_guess_packet(guess_word: str, challenge_id: Optional[int] = None):
    payload = {"command": CMD_GUESS, "guess": guess_word}
    if challenge_id is not None:
        payload["challenge_id"] = challenge_id
    return PACKET_COMMAND, payload


def build_surrender_packet(challenge_id: Optional[int] = None):
    payload = {"command": CMD_SURRENDER}
    if challenge_id is not None:
        payload["challenge_id"] = challenge_id
    return PACKET_COMMAND, payload


def build_add_friend_packet(friend_username: str):
    return PACKET_COMMAND, {
        "command": CMD_SEND_FRIEND_REQUEST,
        "friend_username": friend_username,
    }


def build_list_friends_packet():
    return PACKET_COMMAND, {"command": CMD_LIST_FRIENDS}


def build_get_stats_packet(target_username: Optional[str] = None):
    payload = {"command": CMD_GET_STATS}
    if target_username:
        payload["target_username"] = target_username
    return PACKET_COMMAND, payload


def build_get_ranking_packet():
    return PACKET_COMMAND, {"command": CMD_GET_RANKING}


def build_list_friend_requests_packet():
    return PACKET_COMMAND, {"command": CMD_LIST_FRIEND_REQUESTS}


def build_respond_friend_request_packet(request_id: int, accept: bool):
    return PACKET_COMMAND, {
        "command": CMD_RESPOND_FRIEND_REQUEST,
        "request_id": request_id,
        "accept": accept,
    }


def build_delete_friend_packet(friend_username: str):
    return PACKET_COMMAND, {
        "command": CMD_DELETE_FRIEND,
        "friend_username": friend_username,
    }


def build_create_friend_word_packet(friend_username: str, target_word: str):
    return PACKET_COMMAND, {
        "command": CMD_CREATE_FRIEND_WORD,
        "friend_username": friend_username,
        "target_word": target_word,
    }


def build_list_friend_words_packet():
    return PACKET_COMMAND, {"command": CMD_LIST_FRIEND_WORDS}


def build_create_duel_invite_packet(friend_username: str):
    return PACKET_COMMAND, {
        "command": CMD_CREATE_DUEL_INVITE,
        "friend_username": friend_username,
    }


def build_respond_duel_invite_packet(invite_id: int, accept: bool):
    return PACKET_COMMAND, {
        "command": CMD_RESPOND_DUEL_INVITE,
        "invite_id": invite_id,
        "accept": accept,
    }


def build_duel_guess_packet(duel_id: int, guess_word: str):
    return PACKET_COMMAND, {
        "command": CMD_DUEL_GUESS,
        "duel_id": duel_id,
        "guess": guess_word,
    }


def build_duel_surrender_packet(duel_id: int):
    return PACKET_COMMAND, {
        "command": CMD_DUEL_SURRENDER,
        "duel_id": duel_id,
    }
