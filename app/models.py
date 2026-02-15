from flask_login import UserMixin
from app import mongo, login_manager # <--- Added login_manager
from bson.objectid import ObjectId

class User(UserMixin):
    def __init__(self, user_data):
        # Handle cases where user_data might be None or missing keys
        if user_data:
            self.id = str(user_data["_id"])
            self.username = user_data["username"]
            self.email = user_data.get("email", "")
            self.role = user_data.get("role", "user")
            self.created_at = user_data.get("created_at")
            self.avatar = user_data.get("avatar", "default_avatar.png") # Default avatar
            self.bio = user_data.get("bio", "")
            self.status_message = user_data.get("status_message", "Available")
            self.blocked_users = user_data.get("blocked_users", []) # List of usernames
            self.language = user_data.get("language", "en") # en, hi, es
            self.is_visible = user_data.get("is_visible", True) # Online status visibility

    @staticmethod
    def get_by_username(username):
        user_data = mongo.db.users.find_one({"username": username})
        if user_data:
            return User(user_data)
        return None

    @staticmethod
    def get_by_id(user_id):
        try:
            # Convert string ID back to ObjectId for MongoDB
            user_data = mongo.db.users.find_one({"_id": ObjectId(user_id)})
            if user_data:
                return User(user_data)
        except Exception:
            return None
        return None

# --- THE MISSING PART ---
@login_manager.user_loader
def load_user(user_id):
    return User.get_by_id(user_id)