from flask_login import UserMixin


class User(UserMixin):
    def __init__(self, row):
        self.id = row['id']
        self.username = row['username']
        self.email = row['email']
        self.password_hash = row['password_hash']
        self.totp_secret = row['totp_secret']
        self.totp_enabled = bool(row['totp_enabled'])
        self.is_approved = bool(row['is_approved'])
        self.is_banned = bool(row['is_banned'])

    def get_id(self):
        return str(self.id)