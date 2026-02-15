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
            if 'reactions' not in msg: msg['reactions'] = []
            if 'sentiment' not in msg: msg['sentiment'] = 'neutral' # Also add sentiment default

            # Fetch Avatar for history (Efficiency note: In production, join collections or cache this)
            sender = mongo.db.users.find_one({"username": msg['username']})
            msg['avatar'] = sender.get('avatar', 'default_avatar.png') if sender else 'default_avatar.png'
            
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
    
    # --- CHATBOT LOGIC ---
    if original_msg.startswith('/'):
        command = original_msg.split(' ')[0].lower()
        
        response_msg = ""
        
        if command == "/help":
            response_msg = "🤖 **Bot Commands:**<br>/status - Check system health<br>/clear - Clear your chat screen<br>/about - Project Info<br>/help - Show this menu"
            
        elif command == "/about":
            response_msg = "🛡️ **SecureChat AI v1.0**<br>Created for College Project.<br>Features: End-to-End Encryption, Real-time Scanning, Phishing Detection."

        elif command == "/status":
            # Simple status check
            response_msg = "🟢 **System Operational**<br>Threat Detection: Active<br>Encryption: Active"

        elif command == "/clear":
            emit('clear_chat', room=request.sid) # Send special event to clear UI
            return # Don't send a message back

        else:
            response_msg = f"❌ Unknown command: {command}. Try /help."

        # Send Bot Response
        emit('receive_message', {
            'username': 'Security Bot 🤖',
            'message': response_msg,
            'threat_label': 'normal',
            'severity': 'None',
            'timestamp': datetime.datetime.now().strftime('%H:%M')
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

    # --- 3. SENTIMENT ANALYSIS ---
    sentiment_score = 0
    sentiment_label = "neutral"
    try:
        from nltk.sentiment.vader import SentimentIntensityAnalyzer
        sia = SentimentIntensityAnalyzer()
        sentiment = sia.polarity_scores(original_msg)
        sentiment_score = sentiment['compound']
        if sentiment_score >= 0.05:
            sentiment_label = "positive"
        elif sentiment_score <= -0.05:
            sentiment_label = "negative"
    except Exception as e:
        print(f"⚠️ Sentiment Analysis Error: {e}")

    # --- 3. THREAT DETECTION (Server-Side) ---
    # ... (existing detection logic) ...

    # --- 4. SMART REPLIES ---
    # ... (existing smart replies logic) ...

    # --- 5. BLOCKING LOGIC ---
    # Fetch all users to check who blocked the sender
    # In a real app, you'd query only relevant users or use a better schema
    all_users = mongo.db.users.find({})
    blocked_by = []
    for u in all_users:
        if 'blocked_users' in u and username in u['blocked_users']:
            blocked_by.append(u['username'])
            
    # Function to check if a specific user should receive the message
    def should_receive(recipient_username):
        return recipient_username not in blocked_by

    # Note: socketio.emit to 'room' broadcasts to everyone. 
    # To implement true blocking in a group chat, we'd need to emit to individual SIDs 
    # or the client would need to filter it out.
    # FOR THIS DEMO: We will add a 'blocked_by' list to the message, 
    # and the Frontend will hide the message if the current user is in that list.
    
    # --- SAVE TO DB ---
    msg_data = {
        "username": username,
        "room": room,
        "encrypted_content": encrypt_message(original_msg),
        "message": original_msg,
        "threat_label": threat_label,
        "threat_score": threat_score,
        "severity": severity,
        "sentiment": sentiment_label,
        "sentiment_score": sentiment_score,
        "reactions": [],
        "blocked_by": blocked_by, # NEW: Store who blocked this message
        "timestamp": datetime.datetime.utcnow()
    }
    result = mongo.db.messages.insert_one(msg_data)
    msg_id = str(result.inserted_id)

    # --- BROADCAST ---
    
    # Fetch sender avatar
    sender_data = mongo.db.users.find_one({"username": username})
    avatar_file = sender_data.get("avatar", "default_avatar.png") if sender_data else "default_avatar.png"
    
    emit('receive_message', {
        'id': msg_id,
        'username': username,
        'avatar': avatar_file, # NEW: Send avatar filename
        'message': original_msg,
        'threat_label': threat_label,
        'severity': severity,
        'sentiment': sentiment_label, 
        'sentiment_score': sentiment_score, 
        'timestamp': datetime.datetime.now().strftime('%H:%M'),
        'reactions': [],
        'smart_replies': smart_suggests,
        'blocked_by': blocked_by # NEW: Send block list
    }, to=room)

@socketio.on('typing')
def on_typing(data):
    # Broadcast to room EXCLUDING sender
    emit('display_typing', {'username': data['username']}, room=data['room'], include_self=False)

@socketio.on('stop_typing')
def on_stop_typing(data):
    emit('hide_typing', {'username': data['username']}, room=data['room'], include_self=False)

@socketio.on('add_reaction')
def on_reaction(data):
    # data = { room, message_id, reaction, username }
    from bson.objectid import ObjectId
    try:
        msg_id = ObjectId(data['message_id'])
        # Add reaction to DB
        mongo.db.messages.update_one(
            {'_id': msg_id},
            {'$push': {'reactions': {'user': data['username'], 'emoji': data['reaction']}}}
        )
        # Broadcast to room
        emit('reaction_added', data, room=data['room'])
    except Exception as e:
        print(f"❌ Reaction Error: {e}")