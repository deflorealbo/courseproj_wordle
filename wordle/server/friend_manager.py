from server.database import UserDatabase


class FriendManager:
    def __init__(self, database=None):
        self.db = database or UserDatabase()

    def add_friend_request(self, username: str, friend_username: str):
        return self.db.create_friend_request(username, friend_username)

    def list_friend_requests(self, username: str):
        return self.db.list_friend_requests(username)

    def respond_friend_request(self, request_id: int, receiver: str, accept: bool):
        return self.db.respond_friend_request(request_id, receiver, accept)

    def delete_friend(self, username: str, friend_username: str):
        return self.db.delete_friend(username, friend_username)

    def add_friend(self, username: str, friend_username: str):
        return self.db.add_friend(username, friend_username)

    def list_friends(self, username: str):
        return self.db.list_friends(username)