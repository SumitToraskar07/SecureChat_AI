from flask import request
from flask_socketio import emit, join_room, leave_room
from app import socketio, mongo
from app.encryption import encrypt_message
import datetime
import joblib
import os

# --- 1. SAFE IMPORT FOR PHISHING SCANNER ---
try:
    from app.phishing_scanner import scan_url, extract_url
except ImportError:
    scan_url = None
    extract_url = None

# --- 2. LOAD AI MODEL ---
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
MODEL_PATH = os.path.join(BASE_DIR, '../ml_engine/threat_model.pkl')
VEC_PATH = os.path.join(BASE_DIR, '../ml_engine/vectorizer.pkl')

model = None
vectorizer = None

try:
    model = joblib.load(MODEL_PATH)
    vectorizer = joblib.load(VEC_PATH)
    print("🧠 AI Model Loaded Successfully")
except Exception as e:
    print(f"⚠️ AI Model Error: {e}")

# --- 3. SOCKET EVENTS ---

@socketio.on('join')
def on_join(data):
    username = data['username']
    room = data['room']
    join_room(room)
    print(f"✅ {username} joined room: {room}")

    # --- HISTORY LOADING LOGIC ---
    try:
        # Fetch last 50 messages for this room
        history = list(mongo.db.messages.find({'room': room}).sort('timestamp', 1).limit(50))
        
        clean_history = []
        for msg in history:
            # Convert ObjectId to string for JSON
            msg['_id'] = str(msg['_id'])
            
            # Format timestamp nicely (e.g., "14:30")
            if 'timestamp' in msg and isinstance(msg['timestamp'], datetime.datetime):
                msg['timestamp'] = msg['timestamp'].strftime('%H:%M')
            else:
                msg['timestamp'] = ""

            # Ensure all fields exist to prevent JS errors
            if 'threat_label' not in msg: msg['threat_label'] = 'normal'
            if 'severity' not in msg: msg['severity'] = 'None'
            
            clean_history.append(msg)
        
        # Emit ONLY to the user who joined
        emit('load_history', clean_history, room=request.sid)
        print(f"📜 Sent {len(clean_history)} historical messages to {username}")
        
    except Exception as e:
        print(f"❌ Error loading history: {e}")

@socketio.on('leave')
def on_leave(data):
    username = data['username']
    room = data['room']
    leave_room(room)

@socketio.on('send_message')
def handle_message(data):
    username = data['username']
    original_msg = data['message']
    room = data['room']
    
    # --- CHATBOT (OPTIONAL) ---
    if original_msg == "/help":
        emit('receive_message', {
            'username': 'Security Bot 🤖',
            'message': "Commands: /help, /status, /clear",
            'threat_label': 'normal',
            'severity': 'None'
        }, room=request.sid)
        return

    # --- THREAT DETECTION ---
    threat_label = "normal"
    threat_score = 0
    severity = "None"

    # 1. Phishing Check
    try:
        if extract_url and scan_url:
            url = extract_url(original_msg)
            if url:
                if scan_url(url) == "phishing":
                    threat_label = "phishing"
                    threat_score = 100
                    severity = "Critical"
    except: pass

    # 2. AI Scoring
    if threat_label == "normal" and model:
        try:
            vec = vectorizer.transform([original_msg])
            probs = model.predict_proba(vec)[0]
            max_prob = max(probs)
            pred_class = model.classes_[probs.argmax()]

            if pred_class != "normal":
                threat_label = pred_class
                threat_score = round(max_prob * 100, 1)
                
                if threat_score > 90: severity = "High"
                elif threat_score > 75: severity = "Medium"
                else: severity = "Low"
        except: pass

    # --- SAVE TO DB ---
    msg_data = {
        "username": username,
        "room": room,
        "encrypted_content": encrypt_message(original_msg), # Encrypt text
        "message": original_msg, # Save plain text for demo (in production, remove this!)
        "threat_label": threat_label,
        "threat_score": threat_score,
        "severity": severity,
        "timestamp": datetime.datetime.utcnow()
    }
    mongo.db.messages.insert_one(msg_data)

   # --- BROADCAST ---
   
    emit('receive_message', {
        'username': username,
        'message': original_msg,
        'threat_label': threat_label,
        'severity': severity,
        'timestamp': datetime.datetime.now().strftime('%H:%M') # <--- KEY FIX
    }, to=room)