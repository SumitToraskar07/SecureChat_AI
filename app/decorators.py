from functools import wraps
from flask import flash, redirect, url_for
from flask_login import current_user
from app import mongo

def permission_required(permission_name):
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            # 1. Get user's role name
            user_role = current_user.role # e.g., "Manager"
            
            # 2. Fetch Role definition from DB to get permissions
            role_data = mongo.db.roles.find_one({"name": user_role})
            
            # 3. Check if permission exists in that role
            if not role_data or permission_name not in role_data.get('permissions', []):
                flash("⛔ You do not have permission to access this resource.", "error")
                return redirect(url_for('main.chat'))
                
            return f(*args, **kwargs)
        return decorated_function
    return decorator