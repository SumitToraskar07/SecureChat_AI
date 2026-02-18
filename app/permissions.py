# app/permissions.py

# 1.  all possible permissions in your system
ALL_PERMISSIONS = {
    "view_dashboard": "Access the Admin Dashboard",
    "manage_users": "Create, Block, or Delete Users",
    "manage_roles": "Create and Edit Roles",
    "create_group": "Create new Chat Groups",
    "delete_all_messages": "Delete any message (Moderation)",
    "view_logs": "View Security Logs",
    "send_announcements": "Send System-wide Alerts"
}

# 2.  Default Roles 
DEFAULT_ROLES = {
    "Admin": ["view_dashboard", "manage_users", "manage_roles", "create_group", "delete_all_messages", "view_logs"],
    "Manager": ["create_group", "view_dashboard"],
    "User": [] # Basic chat access only
}