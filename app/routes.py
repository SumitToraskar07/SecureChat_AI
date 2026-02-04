from flask import Blueprint, render_template, redirect, url_for, request, flash, current_app, jsonify
from flask_login import login_user, logout_user, login_required, current_user
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from bson.objectid import ObjectId
from app import mongo, socketio
from app.models import User
from app.encryption import encrypt_message
import datetime
import os
import joblib

# --- NEW IMPORTS FOR IMAGE SCANNING ---
import pytesseract
from PIL import Image
# 🔴 FORCE TESSERACT PATH 
pytesseract.pytesseract.tesseract_cmd = r'/opt/homebrew/bin/tesseract'

main = Blueprint('main', __name__)

# --- LOAD AI MODEL FOR IMAGE SCANNING ---
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
MODEL_PATH = os.path.join(BASE_DIR, '../ml_engine/threat_model.pkl')
VEC_PATH = os.path.join(BASE_DIR, '../ml_engine/vectorizer.pkl')

try:
    model = joblib.load(MODEL_PATH)
    vectorizer = joblib.load(VEC_PATH)
    print("🧠 OCR: AI Model Loaded for Image Scanning")
except:
    model = None
    print("⚠️ OCR: Could not load AI model")

# --- CONFIGURATION ---
ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif'}

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

# --- 1. AUTHENTICATION ROUTES ---

@main.route('/')
def index():
    if current_user.is_authenticated:
        return redirect(url_for('main.chat'))
    return redirect(url_for('main.login'))

@main.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('main.chat'))
        
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        
        user_data = mongo.db.users.find_one({"username": username})
        
        if user_data and check_password_hash(user_data['password'], password):
            user_obj = User(user_data)
            login_user(user_obj)
            return redirect(url_for('main.chat'))
        else:
            flash('Invalid username or password')
            
    return render_template('login.html')

@main.route('/register', methods=['GET', 'POST'])
def register():
    if current_user.is_authenticated:
        return redirect(url_for('main.chat'))
        
    if request.method == 'POST':
        username = request.form.get('username')
        email = request.form.get('email')
        password = request.form.get('password')
        
        if mongo.db.users.find_one({"username": username}):
            flash('Username already exists')
            return redirect(url_for('main.register'))
            
        hashed_password = generate_password_hash(password)
        mongo.db.users.insert_one({
            "username": username,
            "email": email,
            "password": hashed_password,
            "role": "user",
            "created_at": datetime.datetime.utcnow()
        })
        flash('Registration successful! Please login.')
        return redirect(url_for('main.login'))
        
    return render_template('register.html')

@main.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('main.login'))

# --- 2. CHAT & GROUP ROUTES ---

@main.route('/chat')
@login_required
def chat():
    users = list(mongo.db.users.find({"username": {"$ne": current_user.username}}))
    my_groups = list(mongo.db.groups.find({"members": current_user.username}))
    return render_template('chat.html', username=current_user.username, users=users, groups=my_groups)

@main.route('/create_group', methods=['POST'])
@login_required
def create_group():
    group_name = request.form.get('group_name')
    selected_members = request.form.getlist('members')
    selected_members.append(current_user.username)
    selected_members = list(set(selected_members))
    
    if group_name and len(selected_members) > 1:
        mongo.db.groups.insert_one({
            "name": group_name,
            "members": selected_members,
            "created_by": current_user.username,
            "created_at": datetime.datetime.utcnow()
        })
        flash(f'Group "{group_name}" created successfully!')
    else:
        flash('Failed to create group.')
    return redirect(url_for('main.chat'))

@main.route('/admin')
@login_required
def admin_dashboard():
    total_messages = mongo.db.messages.count_documents({})
    total_users = mongo.db.users.count_documents({})
    total_groups = mongo.db.groups.count_documents({})
    spam_count = mongo.db.messages.count_documents({"threat_label": "spam"})
    hate_count = mongo.db.messages.count_documents({"threat_label": "hate"})
    phishing_count = mongo.db.messages.count_documents({"threat_label": "phishing"})
    safe_count = mongo.db.messages.count_documents({"threat_label": "normal"})
    recent_logs = mongo.db.messages.find().sort("timestamp", -1).limit(15)

    return render_template('admin.html', 
                           total_msg=total_messages,
                           total_usr=total_users,
                           total_grp=total_groups,
                           spam=spam_count,
                           hate=hate_count,
                           phishing=phishing_count,
                           safe=safe_count,
                           logs=recent_logs)

# --- 3. THE NEW UPLOAD ROUTE WITH OCR SCANNING ---

@main.route('/upload', methods=['POST'])
@login_required
def upload_file():
    if 'file' not in request.files:
        return {'error': 'No file part'}, 400
        
    file = request.files['file']
    room = request.form.get('room')
    
    if not room: return {'error': 'Room ID missing'}, 400
    if file.filename == '': return {'error': 'No selected file'}, 400
        
    if file and allowed_file(file.filename):
        filename = secure_filename(file.filename)
        timestamp = datetime.datetime.now().strftime("%Y%m%d%H%M%S")
        unique_filename = f"{timestamp}_{filename}"
        
        # Save locally
        save_path = os.path.join(current_app.config['UPLOAD_FOLDER'], unique_filename)
        file.save(save_path)
        
        # --- 🔍 IMAGE CONTENT SCANNING ---
        scan_result = "Clean"
        try:
            # 1. Read Text from Image
            img = Image.open(save_path)
            extracted_text = pytesseract.image_to_string(img)
            print(f"📄 OCR Text: {extracted_text[:50]}...") 

            # 2. Check for Specific Keywords (Hard Block)
            forbidden_words = ["kill", "die", "lottery", "winner", "prize", "urgent", "bomb", "hate"]
            if any(word in extracted_text.lower() for word in forbidden_words):
                os.remove(save_path) # Delete bad file
                return {'error': '⚠️ Upload Blocked: Image contains forbidden content!'}, 406

            # 3. AI Prediction (Soft Flag)
            if model and len(extracted_text) > 5:
                vec = vectorizer.transform([extracted_text])
                pred = model.predict(vec)[0]
                if pred != "normal":
                    scan_result = f"Flagged as {pred}"
                    
        except Exception as e:
            print(f"❌ OCR CRITICAL FAILURE: {e}")
            # FAIL-SAFE: If the scanner breaks, DO NOT let the file through for this test.
            os.remove(save_path)
            return {'error': f'Security Scanner Error: {str(e)}'}, 500

        # --- IF CLEAN, BROADCAST ---
        file_url = url_for('static', filename=f'uploads/{unique_filename}')
        file_msg = f'📎 Shared a file: <a href="{file_url}" target="_blank">{filename}</a>'
        if scan_result != "Clean":
            file_msg += f" <br>⚠️ <em>(AI Warning: Image text {scan_result})</em>"

        # Encrypt & Save
        encrypted_content = encrypt_message(file_msg)
        mongo.db.messages.insert_one({
            "username": current_user.username,
            "room": room,
            "encrypted_content": encrypted_content,
            "threat_label": "normal",
            "timestamp": datetime.datetime.utcnow()
        })
        
        # Emit to Chat
        socketio.emit('receive_message', {
            'username': current_user.username,
            'message': file_msg,
            'threat_label': 'normal',
            'severity': 'None',
            'timestamp': datetime.datetime.now().strftime('%H:%M')
        }, to=room)
        
        return {'status': 'success'}, 200
        
    return {'error': 'File type not allowed'}, 400