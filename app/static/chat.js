/**
 * SecureChat AI - Frontend Logic
 * Handles real-time communication, UI updates, and threat visualization.
 */

// Global State
let currentRoom = "";
const socket = io({
    reconnection: true,
    reconnectionAttempts: Infinity,
    reconnectionDelay: 1000,
    timeout: 20000,
    autoConnect: true
});

// Initialization
document.addEventListener('DOMContentLoaded', () => {
    // Restore Dark Mode
    if (localStorage.getItem('darkMode') === 'enabled') {
        document.body.classList.add('dark-mode');
    }

    // Enter Key Listener
    document.getElementById("message-input").addEventListener("keypress", function (event) {
        if (event.key === "Enter") sendMessage();
    });

    // --- EMOJI PICKER SETUP ---
    try {
        console.log("Initializing Emoji Button...");
        const picker = new EmojiButton({
            zIndex: 10000 // Ensure it's on top
        });
        const trigger = document.querySelector('#emoji-trigger');

        if (!trigger) console.error("Emoji trigger button not found!");

        picker.on('emoji', selection => {
            const input = document.getElementById('message-input');
            input.value += selection.emoji;
            input.focus();
        });

        trigger.addEventListener('click', () => {
            console.log("Emoji button clicked!");
            picker.togglePicker(trigger);
        });
        console.log("Emoji Button initialized successfully.");
    } catch (e) {
        console.error("Failed to initialize Emoji Button:", e);
        alert("Emoji Picker failed to load. Please refresh.");
    }

    // Mobile Menu Toggle (if needed in future)
    // --- TYPING INDICATOR ---
    const messageInput = document.getElementById('message-input');
    let typingTimeout;

    messageInput.addEventListener('input', () => {
        if (currentRoom) {
            socket.emit('typing', { username: myUsername, room: currentRoom });

            clearTimeout(typingTimeout);
            typingTimeout = setTimeout(() => {
                socket.emit('stop_typing', { username: myUsername, room: currentRoom });
            }, 1000);
        }
    });

    socket.on('display_typing', (data) => {
        const typingDiv = document.getElementById('typing-indicator');
        typingDiv.innerText = `${data.username} is typing...`;
        typingDiv.style.display = 'block';
    });

    socket.on('hide_typing', (data) => {
        document.getElementById('typing-indicator').style.display = 'none';
    });
});

// ----------------------
// SOCKET.IO EVENT HANDLERS
// ----------------------

socket.on('connect', () => {
    updateStatus('connected');
    if (currentRoom) {
        // Re-join room on reconnect
        joinRoom(currentRoom, null, true);
    }
});

socket.on('disconnect', () => {
    updateStatus('disconnected');
});

socket.on('reconnect_attempt', () => {
    updateStatus('connecting');
});

socket.on('receive_message', (data) => {
    appendMessage(data);
    updateMoodMeter(data); // NEW: Update mood
});

socket.on('load_history', (history) => {
    const chatBox = document.getElementById('chat-box');
    chatBox.innerHTML = ''; // Clear existing
    history.forEach(data => appendMessage(data));

    // Update mood based on last message in history if exists
    if (history.length > 0) {
        updateMoodMeter(history[history.length - 1]);
    }
});

socket.on('reaction_added', (data) => {
    // data = { room, message_id, reaction, username }
    const msgDiv = document.querySelector(`.message-box[data-id="${data.message_id}"]`);
    if (msgDiv) {
        const reactionsContainer = msgDiv.querySelector('.reactions-container');
        if (reactionsContainer) {
            const reactionSpan = document.createElement('span');
            reactionSpan.className = 'reaction-item';
            reactionSpan.innerText = data.reaction;
            reactionSpan.title = `Reacted by ${data.username}`;
            reactionsContainer.appendChild(reactionSpan);
        }
    }
});

socket.on('clear_chat', () => {
    document.getElementById('chat-box').innerHTML = '';
    const note = document.createElement('div');
    note.className = 'text-center text-muted small mt-3';
    note.innerText = '--- Chat Cleared ---';
    document.getElementById('chat-box').appendChild(note);
});

// ----------------------
// CORE FUNCTIONS
// ----------------------

function updateMoodMeter(data) {
    const moodMeter = document.getElementById('mood-meter');
    if (!moodMeter || !data.sentiment) return;

    let emoji = "😐";
    let text = "Neutral";
    let color = "#888";

    if (data.sentiment === 'positive') {
        emoji = "😊";
        text = "Positive";
        color = "#2ecc71";
    } else if (data.sentiment === 'negative') {
        emoji = "😠";
        text = "Negative";
        color = "#e74c3c";
    }

    moodMeter.innerHTML = `<span style="color:${color}">${emoji} ${text}</span>`;
}

function updateStatus(state) {
    const indicator = document.getElementById('status-light');
    const text = document.getElementById('status-text');

    indicator.className = 'status-indicator'; // Reset

    if (state === 'connected') {
        indicator.classList.add('status-connected');
        text.innerText = 'Connected';
    } else if (state === 'disconnected') {
        indicator.classList.add('status-disconnected');
        text.innerText = 'Disconnected';
    } else if (state === 'connecting') {
        indicator.classList.add('status-connecting');
        text.innerText = 'Reconnecting...';
    }
}

function startPrivateChat(targetUser, element) {
    // Sort usernames to ensure consistent room ID for both users
    const users = [myUsername, targetUser].sort();
    const roomName = users.join('_');
    joinRoom(roomName, element, false, `🔒 ${targetUser}`);
}

function joinRoom(roomID, element, isReconnect = false, displayName = null) {
    if (currentRoom && !isReconnect) {
        socket.emit('leave', { username: myUsername, room: currentRoom });
    }

    currentRoom = roomID;

    // Update UI
    if (displayName) {
        document.getElementById('current-room-name').innerText = displayName;
    } else if (roomID === 'global') {
        document.getElementById('current-room-name').innerText = '🌍 Global Chat';
    } else if (roomID.startsWith('group_')) {
        // We usually pass the display name, but if missing, fallback
        if (!displayName) document.getElementById('current-room-name').innerText = '👥 Group Chat';
    }

    // Highlight active user/group
    if (element) {
        document.querySelectorAll('.user-item').forEach(el => el.classList.remove('active-user'));
        element.classList.add('active-user');
    }

    // Clear chat if not a reconnect
    if (!isReconnect) {
        document.getElementById('chat-box').innerHTML = '';
        // Reset Mood Meter
        const moodMeter = document.getElementById('mood-meter');
        if (moodMeter) moodMeter.innerHTML = "😐 Neutral";
    }

    socket.emit('join', { username: myUsername, room: currentRoom });
}

function switchRoom(roomID, element, displayName) {
    joinRoom(roomID, element, false, displayName);
}

function sendMessage() {
    if (!currentRoom) return alert("Please select a chat to start messaging.");

    const input = document.getElementById('message-input');
    const message = input.value.trim();

    if (message) {
        socket.emit('send_message', {
            username: myUsername,
            message: message,
            room: currentRoom
        });

        // Stop typing immediately upon send
        socket.emit('stop_typing', { username: myUsername, room: currentRoom });

        input.value = "";
        input.focus();
    }
}

// ----------------------
// SMART REPLIES
// ----------------------

function renderSmartReplies(suggestions) {
    const container = document.getElementById('smart-replies-container');
    if (!container) return; // Should be added to HTML first

    container.innerHTML = ''; // Clear previous

    if (suggestions && suggestions.length > 0) {
        suggestions.forEach(text => {
            const chip = document.createElement('div');
            chip.className = 'smart-reply-chip';
            chip.innerText = text;
            chip.onclick = () => {
                const input = document.getElementById('message-input');
                input.value = text;
                sendMessage();
                container.innerHTML = ''; // Clear after use
            };
            container.appendChild(chip);
        });
        container.style.display = 'flex';
    } else {
        container.style.display = 'none';
        container.innerHTML = '';
    }
}

// ----------------------
// MESSAGE RENDERING
// ----------------------

function appendMessage(data) {
    const chatBox = document.getElementById('chat-box');
    const msgDiv = document.createElement('div');
    const msgId = data._id || data.id; // Handle both history and new messages

    msgDiv.setAttribute('data-id', msgId);

    // Format timestamp
    let timeDisplay = data.timestamp;
    if (!timeDisplay || timeDisplay === "undefined") {
        const now = new Date();
        timeDisplay = now.getHours() + ":" + String(now.getMinutes()).padStart(2, '0');
    }

    // ----------------------
    // PRIVACY: BLOCKING
    // ----------------------
    if (data.blocked_by && data.blocked_by.includes(myUsername)) {
        return; // Do not render message if I blocked the sender (or vice versa logic depending on implementation)
    }
    // Wait, the logic in backend was: blocked_by = [users who blocked the sender]
    // If I am in blocked_by, it means I blocked the sender. So I shouldn't see it.

    // Determine basic style classes
    let msgClass = "message-box";
    if (data.username === myUsername) {
        msgClass += " my-message";
    } else if (data.username === "Security Bot 🤖") {
        msgClass += " system-message";
    } else {
        msgClass += " other-message";
        // ONLY SHOW SMART REPLIES IF MESSAGE IS FROM OTHERS
        if (data.smart_replies) {
            renderSmartReplies(data.smart_replies);
        }
    }

    // Prepare Reactions HTML
    let reactionsHtml = '<div class="reactions-container">';
    if (data.reactions && Array.isArray(data.reactions)) {
        data.reactions.forEach(r => {
            reactionsHtml += `<span class="reaction-item" title="Reacted by ${r.user}">${r.emoji}</span>`;
        });
    }
    reactionsHtml += '</div>';

    // Reaction Button (only for non-system messages)
    const reactionBtn = (data.username !== "Security Bot 🤖")
        ? `<button class="btn-react" onclick="showReactionMenu('${msgId}')">❤️</button>`
        : '';

    // Avatar Logic
    let avatarUrl = "https://ui-avatars.com/api/?name=" + data.username + "&background=random";
    if (data.avatar && data.avatar !== "default_avatar.png") {
        avatarUrl = `/static/uploads/avatars/${data.avatar}`;
    }
    const avatarHtml = `<img src="${avatarUrl}" class="msg-avatar" alt="A">`;

    // Check for threat using the received threat_label
    const isThreat = ['spam', 'hate', 'phishing', 'offensive'].includes(data.threat_label);

    if (isThreat) {
        msgDiv.className = `${msgClass} threat-warning threat-${data.threat_label}`;

        // Severity Badge Color
        let severityClass = "badge-low";
        if (data.severity === "High" || data.severity === "Critical") severityClass = "badge-critical";
        else if (data.severity === "Medium") severityClass = "badge-medium";

        msgDiv.innerHTML = `
            <div class="d-flex justify-content-between align-items-center mb-2">
                <div class="d-flex align-items-center">
                    ${avatarHtml}
                    <strong class="ms-2">${data.username}</strong>
                </div>
                <span class="badge-threat ${severityClass}">
                    ${data.severity || 'Detected'} Risk
                </span>
            </div>
            <div class="threat-content-placeholder">
                <i class="fas fa-exclamation-triangle text-danger me-1"></i>
                <em>Content flagged as <strong>${data.threat_label.toUpperCase()}</strong></em>
            </div>
            <div class="actual-content" style="display:none; margin-top:10px; border-top:1px dashed #ccc; padding-top:5px;">
                ${data.message}
                <div class="text-end text-muted small mt-1">${timeDisplay}</div>
            </div>
            <button class="btn-reveal w-100 mt-2" onclick="toggleReveal(this)">
                👁️ Reveal Content
            </button>
        `;
    } else {
        // Normal Message
        msgDiv.className = msgClass;

        let sentimentDot = "";
        if (data.sentiment === 'positive') sentimentDot = " <span title='Positive' style='color:#2ecc71; font-size:0.8em'>😊</span>";
        else if (data.sentiment === 'negative') sentimentDot = " <span title='Negative' style='color:#e74c3c; font-size:0.8em'>😠</span>";

        msgDiv.innerHTML = `
            <div class="d-flex justify-content-between align-items-center">
                <div class="d-flex align-items-center">
                    ${avatarHtml}
                    <strong class="ms-2">${data.username}</strong>
                </div>
                <small class="text-muted ms-2" style="font-size:0.75em; opacity:0.8">${timeDisplay}${sentimentDot}</small>
            </div>
            <div class="mt-1 ps-4 ms-2"> <!-- Indent message content -->
                ${data.message}
                ${reactionBtn}
            </div>
            ${reactionsHtml}
        `;
    }

    chatBox.appendChild(msgDiv);
    chatBox.scrollTop = chatBox.scrollHeight;
}

function showReactionMenu(msgId) {
    const emojis = ['👍', '❤️', '😂', '😮', '😢'];
    const emoji = prompt("Choose reaction: " + emojis.join(" ")); // Simple prompt for now
    if (emojis.includes(emoji)) {
        socket.emit('add_reaction', {
            room: currentRoom,
            message_id: msgId,
            reaction: emoji,
            username: myUsername
        });
    } else if (emoji) {
        alert("Invalid emoji. Use standard ones.");
    }
}

function toggleReveal(btn) {
    const content = btn.parentElement.querySelector('.actual-content');
    const isHidden = content.style.display === 'none';

    content.style.display = isHidden ? 'block' : 'none';
    btn.innerHTML = isHidden ? '🙈 Hide Content' : '👁️ Reveal Content';
}

// ----------------------
// FILE UPLOAD
// ----------------------

function uploadFile() {
    if (!currentRoom) return alert("Select a chat first!");

    const fileInput = document.getElementById('file-upload');
    const file = fileInput.files[0];
    if (!file) return;

    // UI Feedback
    const statusEl = document.getElementById('upload-status');
    statusEl.style.display = 'inline-block';
    statusEl.innerHTML = '<span class="spinner-border spinner-border-sm"></span> Uploading...';
    statusEl.className = 'text-info ms-2 small';

    const formData = new FormData();
    formData.append('file', file);
    formData.append('room', currentRoom);

    fetch('/upload', { method: 'POST', body: formData })
        .then(res => res.json())
        .then(data => {
            if (data.error) {
                alert(data.error);
                statusEl.innerText = "Failed ❌";
                statusEl.className = "text-danger ms-2 small";
            } else {
                statusEl.innerText = "Sent ✅";
                statusEl.className = "text-success ms-2 small";
                setTimeout(() => { statusEl.style.display = 'none'; }, 2000);
            }
        })
        .catch(err => {
            console.error(err);
            statusEl.innerText = "Error ❌";
        });

    fileInput.value = ""; // Reset
}

// ----------------------
// STEGANOGRAPHY
// ----------------------

let stegoImageFile = null;

function handleStegoFileSelect(input) {
    if (input.files && input.files[0]) {
        stegoImageFile = input.files[0];
        document.getElementById('stego-preview').style.display = 'block';
        document.getElementById('stego-preview').src = URL.createObjectURL(stegoImageFile);
        document.getElementById('stego-controls').style.display = 'block';
    }
}

function sendStegoMessage() {
    if (!currentRoom) return alert("Select a chat first!");
    if (!stegoImageFile) return alert("Select an image first!");

    const secretMsg = document.getElementById('stego-message').value;
    if (!secretMsg) return alert("Enter a secret message!");

    const formData = new FormData();
    formData.append('image', stegoImageFile);
    formData.append('message', secretMsg);

    // UI Feedback
    const btn = document.getElementById('btn-send-stego');
    const originalText = btn.innerText;
    btn.innerText = "Encrypting & Sending...";
    btn.disabled = true;

    fetch('/api/stegano/encode', { method: 'POST', body: formData })
        .then(res => res.json())
        .then(data => {
            if (data.status === 'success') {
                // Send the encoded image as a normal file message, but marked
                const fileMsg = `🕵️ <strong>Hidden Message</strong><br>
                                 <img src="${data.url}" class="stego-image" style="max-width: 200px; border: 2px solid #4e54c8; border-radius: 10px; cursor: pointer;" 
                                 onclick="decodeStego('${data.filename}')" title="Click to Reveal Secret">
                                 <br><small class="text-muted">(Click image to decrypt)</small>`;

                socket.emit('send_message', {
                    username: myUsername,
                    message: fileMsg,
                    room: currentRoom
                });

                // Reset UI
                document.getElementById('stego-modal-close').click();
                stegoImageFile = null;
                document.getElementById('stego-message').value = "";
                document.getElementById('stego-preview').style.display = 'none';
                document.getElementById('stego-controls').style.display = 'none';
            } else {
                alert("Error: " + data.error);
            }
        })
        .catch(err => {
            console.error(err);
            alert("Encryption failed.");
        })
        .finally(() => {
            btn.innerText = originalText;
            btn.disabled = false;
        });
}

function decodeStego(filename) {
    const enteredPass = prompt("Enter decryption key (if any) or just click OK to reveal:");
    if (enteredPass === null) return;

    fetch('/api/stegano/decode', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ filename: filename })
    })
        .then(res => res.json())
        .then(data => {
            if (data.status === 'success') {
                alert("🔓 DECODED MESSAGE:\n\n" + data.message);
            } else {
                alert("❌ " + data.message); // e.g. "No hidden message found"
            }
        })
        .catch(err => {
            console.error(err);
            alert("Decoding failed.");
        });
}

// ----------------------
// UTILITIES
// ----------------------

function toggleDarkMode() {
    document.body.classList.toggle('dark-mode');
    const isDark = document.body.classList.contains('dark-mode');
    localStorage.setItem('darkMode', isDark ? 'enabled' : 'disabled');
}
