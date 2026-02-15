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
# Steganography Import
try:
    from stegano import lsb
except ImportError:
    print("Warning: 'stegano' library not found. Install with `pip install stegano`")

# 🔴 FORCE TESSERACT PATH 
# Attempt to find tesseract on Windows if the Mac path doesn't exist
if os.name == 'nt':
    # Common Windows paths
    possible_paths = [
        r'C:\Program Files\Tesseract-OCR\tesseract.exe',
        r'C:\Program Files (x86)\Tesseract-OCR\tesseract.exe',
        os.path.join(os.getenv('LOCALAPPDATA', ''), r'Tesseract-OCR\tesseract.exe')
    ]
    for path in possible_paths:
        if os.path.exists(path):
            pytesseract.pytesseract.tesseract_cmd = path
            break
else:
    # Default to Mac/Linux path or system PATH
    if os.path.exists('/opt/homebrew/bin/tesseract'):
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

@main.route('/dashboard')
@login_required
def user_dashboard():
    # 1. Get Stats
    msg_count = mongo.db.messages.count_documents({"username": current_user.username})
    group_count = mongo.db.groups.count_documents({"members": current_user.username})
    
    # 2. Get Recent Messages
    recent_msgs = mongo.db.messages.find({"username": current_user.username})\
                                   .sort("timestamp", -1)\
                                   .limit(5)
    
    return render_template('dashboard.html',
                           user=current_user,
                           msg_count=msg_count,
                           group_count=group_count,
                           role=current_user.role,
                           recent_msgs=recent_msgs)

@main.route('/settings', methods=['GET', 'POST'])
@login_required
def settings():
    if request.method == 'POST':
        action = request.form.get('action') 

        if action == 'clear_history':
            # Delete messages where user is sender or (optional) recipient
            # For this demo, we'll just delete their own sent messages or clear their copy
            # Since we don't have per-user copies, we will delete messages SENT by them.
            mongo.db.messages.delete_many({"username": current_user.username})
            flash('Your chat history has been cleared.', 'warning')
            return redirect(url_for('main.settings'))
            
        # 1. Update Text/Select Fields
        bio = request.form.get('bio')
        status = request.form.get('status_message')
        language = request.form.get('language')
        is_visible = True if request.form.get('is_visible') == 'on' else False
        
        # Parse Blocked Users (comma-separated for now, or handled via separate UI)
        blocked_input = request.form.get('blocked_users', '')
        blocked_list = [u.strip() for u in blocked_input.split(',') if u.strip()]

        mongo.db.users.update_one(
            {"username": current_user.username},
            {"$set": {
                "bio": bio, 
                "status_message": status,
                "language": language,
                "is_visible": is_visible,
                "blocked_users": blocked_list
            }}
        )

        # 2. Handle Avatar Upload
        if 'avatar' in request.files:
            file = request.files['avatar']
            if file and allowed_file(file.filename):
                filename = secure_filename(file.filename)
                ext = filename.rsplit('.', 1)[1].lower()
                new_filename = f"{current_user.username}.{ext}"
                
                avatars_dir = os.path.join(current_app.config['UPLOAD_FOLDER'], 'avatars')
                os.makedirs(avatars_dir, exist_ok=True)
                
                # Check file size (restrict to 2MB)
                file.seek(0, os.SEEK_END)
                if file.tell() > 2 * 1024 * 1024:
                    flash('File too large (Max 2MB)', 'error')
                else:
                    file.seek(0)
                    save_path = os.path.join(avatars_dir, new_filename)
                    file.save(save_path)
                    
                    mongo.db.users.update_one(
                        {"username": current_user.username},
                        {"$set": {"avatar": new_filename}}
                    )

        flash('Settings updated successfully!')
        return redirect(url_for('main.settings'))
    return render_template('settings.html', user=current_user)

# --- 3. THE NEW UPLOAD ROUTE WITH OCR SCANNING ---

@main.route('/api/stegano/encode', methods=['POST'])
@login_required
def encode_stegano():
    print("🔍 Steganography: Encode request received") # Debug log
    
    # Check if library is available
    if 'lsb' not in globals():
        print("❌ Steganography Error: 'stegano' library not loaded")
        return jsonify({'error': 'Steganography library not installed on server'}), 500

    if 'image' not in request.files or 'message' not in request.form:
        print("❌ Steganography Error: Missing image or message")
        return jsonify({'error': 'Missing image or message'}), 400
    
    file = request.files['image']
    message = request.form['message']
    
    if file and allowed_file(file.filename):
        filename = secure_filename(file.filename)
        print(f"📄 Processing file: {filename}")
        
        # Create a unique filename for the encoded image
        token = secrets.token_hex(8)
        
        upload_folder = current_app.config['UPLOAD_FOLDER']
        # Save original temporarily
        temp_path = os.path.join(upload_folder, f"temp_{token}_{filename}")
        file.save(temp_path)
        
        try:
            # Convert to RGB to ensure compatibility
            img = Image.open(temp_path).convert('RGB')
            # Save as PNG to avoid compression artifacts (essential for steganography)
            prep_filename = f"prep_{token}.png"
            prep_path = os.path.join(upload_folder, prep_filename)
            img.save(prep_path, 'PNG')
            
            # Encode logic
            print(f"🔒 Encrypting message into: {prep_filename}")
            secret = lsb.hide(prep_path, message)
            
            # Force PNG extension for result
            final_filename = f"steg_{token}_{filename.rsplit('.', 1)[0]}.png"
            save_path = os.path.join(upload_folder, final_filename)
            secret.save(save_path)
            
            # Clean up temps
            if os.path.exists(temp_path): os.remove(temp_path)
            if os.path.exists(prep_path): os.remove(prep_path)
            
            print(f"✅ Stegano Success: {final_filename}")
            return jsonify({
                'status': 'success',
                'filename': final_filename,
                'url': url_for('static', filename=f'uploads/{final_filename}')
            })
        except Exception as e:
            print(f"❌ Stegano Error: {str(e)}") # Log to console
            if os.path.exists(temp_path): os.remove(temp_path)
            return jsonify({'error': str(e)}), 500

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
            print(f"⚠️ OCR Warning: Could not scan image (Tesseract generic error): {e}")
            # SOFT FAIL: Allow file, but mark as unscanned
            scan_result = "Unscanned (OCR Error)"
            # Do NOT delete file or return error, just proceed.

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