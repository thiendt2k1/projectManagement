from flask import Blueprint, request, jsonify, abort
from flask_login import login_required, current_user
from backend.models import db, User, Department, Room
from backend.permissions import require_role, can_manage_user

dept_bp = Blueprint('departments', __name__)


def serialize_room(room):
    return {
        'id': room.id,
        'name': room.name,
        'department_id': room.department_id,
        'lead': {'id': room.lead.id, 'username': room.lead.username} if room.lead else None,
        'user_count': len(room.users),
    }


def serialize_department(dept):
    return {
        'id': dept.id,
        'name': dept.name,
        'head': {'id': dept.head.id, 'username': dept.head.username} if dept.head else None,
        'rooms': [serialize_room(r) for r in dept.rooms],
        'user_count': len(dept.users),
    }


@dept_bp.route('/api/departments', methods=['GET'])
@login_required
def list_departments():
    return jsonify([serialize_department(d) for d in Department.query.order_by(Department.name)])


@dept_bp.route('/api/departments', methods=['POST'])
@login_required
@require_role('Admin')
def create_department():
    data = request.json or {}
    name = (data.get('name') or '').strip()
    if not name:
        return jsonify({'error': 'Name required'}), 400
    if Department.query.filter_by(name=name).first():
        return jsonify({'error': 'Department already exists'}), 400
    dept = Department(name=name)
    db.session.add(dept)
    db.session.commit()
    return jsonify({'id': dept.id, 'name': dept.name})


@dept_bp.route('/api/departments/<int:dept_id>', methods=['PUT'])
@login_required
@require_role('Admin')
def update_department(dept_id):
    dept = Department.query.get_or_404(dept_id)
    data = request.json or {}
    if data.get('name'):
        dept.name = data['name'].strip()
    if 'head_user_id' in data:
        dept.head_user_id = data['head_user_id'] or None
    db.session.commit()
    return jsonify(serialize_department(dept))


@dept_bp.route('/api/departments/<int:dept_id>', methods=['DELETE'])
@login_required
@require_role('Admin')
def delete_department(dept_id):
    dept = Department.query.get_or_404(dept_id)
    for u in dept.users:
        u.department_id = None
    for t in dept.tasks:
        t.department_id = None
    db.session.delete(dept)
    db.session.commit()
    return jsonify({'status': 'success'})


@dept_bp.route('/api/departments/<int:dept_id>/head', methods=['POST'])
@login_required
@require_role('Admin')
def set_department_head(dept_id):
    dept = Department.query.get_or_404(dept_id)
    user_id = (request.json or {}).get('user_id')
    dept.head_user_id = user_id or None
    db.session.commit()
    return jsonify({'status': 'success'})


@dept_bp.route('/api/departments/<int:dept_id>/rooms', methods=['POST'])
@login_required
@require_role('Admin')
def create_room(dept_id):
    Department.query.get_or_404(dept_id)
    data = request.json or {}
    name = (data.get('name') or '').strip()
    if not name:
        return jsonify({'error': 'Name required'}), 400
    room = Room(name=name, department_id=dept_id)
    db.session.add(room)
    db.session.commit()
    return jsonify({'id': room.id, 'name': room.name, 'department_id': dept_id})


@dept_bp.route('/api/rooms/<int:room_id>', methods=['PUT'])
@login_required
def update_room(room_id):
    room = Room.query.get_or_404(room_id)
    if current_user.role != 'Admin' and not (
        room.department and current_user.id == room.department.head_user_id
    ):
        return jsonify({'error': 'Insufficient permissions'}), 403
    data = request.json or {}
    if data.get('name'):
        room.name = data['name'].strip()
    if 'lead_user_id' in data:
        room.lead_user_id = data['lead_user_id'] or None
    db.session.commit()
    return jsonify(serialize_room(room))


@dept_bp.route('/api/rooms/<int:room_id>', methods=['DELETE'])
@login_required
def delete_room(room_id):
    room = Room.query.get_or_404(room_id)
    if current_user.role != 'Admin' and not (
        room.department and current_user.id == room.department.head_user_id
    ):
        return jsonify({'error': 'Insufficient permissions'}), 403
    for u in room.users:
        u.room_id = None
    db.session.delete(room)
    db.session.commit()
    return jsonify({'status': 'success'})


@dept_bp.route('/api/departments/<int:dept_id>/users', methods=['POST'])
@login_required
def assign_user_to_department(dept_id):
    dept = Department.query.get_or_404(dept_id)
    if current_user.role != 'Admin' and current_user.id != dept.head_user_id:
        return jsonify({'error': 'Insufficient permissions'}), 403
    user_id = (request.json or {}).get('user_id')
    user = db.session.get(User, user_id) if user_id else None
    if not user:
        return jsonify({'error': 'User not found'}), 404
    if not can_manage_user(current_user, user) and current_user.role != 'Admin':
        return jsonify({'error': 'Insufficient permissions'}), 403
    user.department_id = dept.id
    db.session.commit()
    return jsonify({'status': 'success'})


@dept_bp.route('/api/rooms/<int:room_id>/users', methods=['POST'])
@login_required
def assign_user_to_room(room_id):
    room = Room.query.get_or_404(room_id)
    if current_user.role != 'Admin' and not (
        room.department and current_user.id == room.department.head_user_id
    ) and current_user.id != room.lead_user_id:
        return jsonify({'error': 'Insufficient permissions'}), 403
    user_id = (request.json or {}).get('user_id')
    user = db.session.get(User, user_id) if user_id else None
    if not user:
        return jsonify({'error': 'User not found'}), 404
    if not can_manage_user(current_user, user) and current_user.role != 'Admin':
        return jsonify({'error': 'Insufficient permissions'}), 403
    user.room_id = room.id
    if room.department:
        user.department_id = room.department.id
    db.session.commit()
    return jsonify({'status': 'success'})
