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