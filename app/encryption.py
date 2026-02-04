from cryptography.fernet import Fernet
import os

# In a real production app, this key should be stored in .env and NEVER changed.
# For this project, we generate one if it doesn't exist, or use a hardcoded one for simplicity.
# Let's use a fixed key for development so you can restart the server without losing decryption ability.

# Generate a key: Fernet.generate_key() -> b'your_key_here'
# We will use a fallback key for this student project.
KEY = b'w1rQ5_X4fKjGz2p7L9v8M3n0_A6sB8cD4eF6gH8jK0L=' 

cipher = Fernet(KEY)

def encrypt_message(message):
    """Encrypts a string message."""
    if not message:
        return ""
    encrypted_bytes = cipher.encrypt(message.encode())
    return encrypted_bytes.decode() # Return as string for MongoDB storage

def decrypt_message(encrypted_message):
    """Decrypts a string message."""
    try:
        decrypted_bytes = cipher.decrypt(encrypted_message.encode())
        return decrypted_bytes.decode()
    except Exception as e:
        return "[Error: Decryption Failed]"