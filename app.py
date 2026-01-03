from flask import Flask, render_template, request, jsonify, session, redirect, url_for
from flask_socketio import SocketIO, emit, join_room, leave_room
import uuid
from datetime import datetime

app = Flask(__name__)
app.config['SECRET_KEY'] = 'sornodod-call-secret-key-2024'
socketio = SocketIO(app, cors_allowed_origins="*")

rooms = {}
users = {}

class Room:
    def __init__(self, room_id, creator_name, creator_id):
        self.id = room_id
        self.creator_id = creator_id
        self.creator_name = creator_name
        self.participants = {}
        self.created_at = datetime.now()
    
    def add_participant(self, user_id, user_name):
        self.participants[user_id] = {
            'id': user_id,
            'name': user_name,
            'muted': True,
            'speaking': False,
            'screen_sharing': False,
            'joined_at': datetime.now().isoformat()
        }
        users[user_id] = {'room': self.id, 'name': user_name}
    
    def remove_participant(self, user_id):
        if user_id in self.participants:
            del self.participants[user_id]
        if user_id in users:
            del users[user_id]
    
    def get_participants_info(self):
        participants_copy = {}
        for user_id, data in self.participants.items():
            participants_copy[user_id] = {
                'id': data['id'],
                'name': data['name'],
                'muted': data['muted'],
                'speaking': data['speaking'],
                'screen_sharing': data['screen_sharing'],
                'joined_at': data['joined_at']
            }
        return participants_copy

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/lobby')
def lobby():
    if 'user_id' not in session:
        return redirect('/')
    return render_template('lobby.html', user_name=session['user_name'])

@app.route('/set_name', methods=['POST'])
def set_name():
    name = request.form.get('name')
    if name:
        user_id = str(uuid.uuid4())[:8]
        session['user_id'] = user_id
        session['user_name'] = name
        return jsonify({'success': True, 'user_id': user_id})
    return jsonify({'error': 'Name cannot be empty'}), 400

@app.route('/create_room')
def create_room():
    if 'user_id' not in session:
        return redirect('/')
    
    room_id = str(uuid.uuid4())[:8]
    rooms[room_id] = Room(room_id, session['user_name'], session['user_id'])
    
    session['current_room'] = room_id
    
    return render_template('room.html', 
                         room_id=room_id,
                         user_name=session['user_name'],
                         user_id=session['user_id'])

@app.route('/join_room', methods=['POST'])
def join_room_route():
    if 'user_id' not in session:
        return redirect('/')
    
    room_id = request.form.get('room_id')
    if room_id in rooms:
        session['current_room'] = room_id
        return jsonify({'success': True, 'redirect': f'/room/{room_id}'})
    
    return jsonify({'error': 'Room not found'}), 404

@app.route('/room/<room_id>')
def room(room_id):
    if 'user_id' not in session:
        return redirect('/')
    
    if room_id not in rooms:
        return "Room not found", 404
    
    session['current_room'] = room_id
    
    return render_template('room.html',
                         room_id=room_id,
                         user_name=session['user_name'],
                         user_id=session['user_id'])

@socketio.on('connect')
def handle_connect():
    print(f'Client connected: {request.sid}')

@socketio.on('join')
def handle_join(data):
    room_id = data.get('room_id')
    user_id = session.get('user_id')
    user_name = session.get('user_name')
    
    if not all([room_id, user_id, user_name]):
        return
    
    join_room(room_id)
    
    if room_id not in rooms:
        rooms[room_id] = Room(room_id, user_name, user_id)
    
    rooms[room_id].add_participant(user_id, user_name)
    
    emit('user_joined', {
        'user_id': user_id,
        'user_name': user_name,
        'participants': rooms[room_id].get_participants_info()
    }, room=room_id)

@socketio.on('leave')
def handle_leave(data):
    room_id = data.get('room_id')
    user_id = session.get('user_id')
    
    if room_id in rooms and user_id:
        leave_room(room_id)
        rooms[room_id].remove_participant(user_id)
        
        if room_id in rooms:
            emit('user_left', {
                'user_id': user_id,
                'participants': rooms[room_id].get_participants_info()
            }, room=room_id)
        
        if 'current_room' in session:
            session.pop('current_room')

@socketio.on('toggle_mute')
def handle_toggle_mute(data):
    room_id = data.get('room_id')
    user_id = session.get('user_id')
    muted = data.get('muted')
    
    if room_id in rooms and user_id in rooms[room_id].participants:
        rooms[room_id].participants[user_id]['muted'] = muted
        emit('user_updated', {
            'user_id': user_id,
            'muted': muted
        }, room=room_id)

@socketio.on('user_speaking')
def handle_user_speaking(data):
    room_id = data.get('room_id')
    user_id = session.get('user_id')
    speaking = data.get('speaking')
    
    if room_id in rooms and user_id in rooms[room_id].participants:
        rooms[room_id].participants[user_id]['speaking'] = speaking
        emit('user_speaking_status', {
            'user_id': user_id,
            'speaking': speaking
        }, room=room_id)

@socketio.on('toggle_screen_share')
def handle_toggle_screen_share(data):
    room_id = data.get('room_id')
    user_id = session.get('user_id')
    sharing = data.get('sharing')
    
    if room_id in rooms and user_id in rooms[room_id].participants:
        rooms[room_id].participants[user_id]['screen_sharing'] = sharing
        emit('user_updated', {
            'user_id': user_id,
            'screen_sharing': sharing
        }, room=room_id)

@socketio.on('disconnect')
def handle_disconnect():
    user_id = session.get('user_id')
    if user_id and user_id in users:
        room_id = users[user_id]['room']
        if room_id in rooms:
            rooms[room_id].remove_participant(user_id)
            if room_id in rooms:
                emit('user_left', {
                    'user_id': user_id,
                    'participants': rooms[room_id].get_participants_info()
                }, room=room_id)

if __name__ == '__main__':
    socketio.run(app, host='0.0.0.0', port=5000, debug=True)
