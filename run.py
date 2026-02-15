from app import create_app, socketio

app = create_app()

if __name__ == '__main__':
    print("🚀 Starting SecureChat Server...")
    # debug=True allows the server to auto-restart when you change code
    socketio.run(app, debug=True, port=5001, host='0.0.0.0')