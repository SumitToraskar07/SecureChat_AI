from flask import Flask
from flask_socketio import SocketIO
from flask_pymongo import PyMongo
from flask_login import LoginManager
import os
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# Initialize extensions
mongo = PyMongo()
socketio = SocketIO(async_mode='threading')
login_manager = LoginManager()

def create_app():
    app = Flask(__name__)
    
    # Configuration
    app.config["SECRET_KEY"] = os.getenv("SECRET_KEY", "fallback_secret_key")
    app.config["MONGO_URI"] = "mongodb://localhost:27017/SecureChat_Final_DB"
    app.config['UPLOAD_FOLDER'] = os.path.join(os.getcwd(), 'app/static/uploads')
    app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # 16MB limit

    # Initialize Plugins
    mongo.init_app(app)
    socketio.init_app(app, cors_allowed_origins="*")
    login_manager.init_app(app)
    login_manager.login_view = "main.login"

    # Register Routes
    from .routes import main
    app.register_blueprint(main)

    # --- CRITICAL FIX: Load Socket Events ---
    # This was missing! It connects the chat logic to the server.
    from . import socket_events 
    # ----------------------------------------

    return app