from app import create_app, mongo
from app.permissions import DEFAULT_ROLES

app = create_app()

with app.app_context():
    # Create the collections if they don't exist
    for role_name, perms in DEFAULT_ROLES.items():
        if not mongo.db.roles.find_one({"name": role_name}):
            mongo.db.roles.insert_one({
                "name": role_name,
                "permissions": perms
            })
            print(f"✅ Created Role: {role_name}")
            
    # CRITICAL: Make your specific user the Super Admin
    mongo.db.users.update_one(
        {"username": "Sumit_Admin@secure"},
        {"$set": {"role": "Admin"}}
    )
    print("✅ Assigned Admin role to Sumit_Admin@secure")