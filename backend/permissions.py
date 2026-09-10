from flask import jsonify


ROLE_LEVELS = {'Admin': 3, 'Manager': 2, 'Staff': 1}


def user_role_level(user) -> int:
    """Effective permission level. Dept heads / room leads get +1 (max 3)."""
    base = ROLE_LEVELS.get(user.role, 1)
    level = base
    if base == 1:
        for dept in user.headed_departments:
            level = max(level, 2)
        for room in user.led_rooms:
            level = max(level, 2)
    return min(level, 3)


def is_department_head(user, department_id) -> bool:
    return any(d.id == department_id for d in user.headed_departments)


def is_room_lead(user, room_id) -> bool:
    return any(r.id == room_id for r in user.led_rooms)


def visible_users(actor):
    """Users the actor may see/manage."""
    from backend.models import User
    if actor.role == 'Admin':
        return User.query
    if actor.role == 'Manager':
        return User.query
    ids = {actor.id}
    # subordinates
    for s in actor.subordinates:
        ids.add(s.id)
    for dept in actor.headed_departments:
        for u in dept.users:
            ids.add(u.id)
    for room in actor.led_rooms:
        for u in room.users:
            ids.add(u.id)
    return User.query.filter(User.id.in_(ids or {actor.id}))


def can_manage_user(actor, target) -> bool:
    if actor.id == target.id:
        return True
    if actor.role == 'Admin':
        return True
    if actor.role == 'Manager':
        return target.manager_id == actor.id
    if target.role == 'Admin':
        return False
    if is_department_head(actor, target.department_id):
        return user_role_level(actor) >= user_role_level(target)
    if target.room_id and is_room_lead(actor, target.room_id):
        return user_role_level(actor) >= user_role_level(target)
    return False


def scoped_tasks(actor):
    """Query of tasks the actor may view."""
    from backend.models import Task
    if actor.role in ('Admin', 'Manager'):
        return Task.query
    return Task.query.filter(
        (Task.assignee_id == actor.id) |
        (Task.co_assignees.any(id=actor.id)) |
        (Task.assigner_id == actor.id) |
        (Task.created_by_id == actor.id)
    )


def require_role(*roles):
    """Decorator for endpoints; returns 403 JSON when insufficient."""
    from functools import wraps
    from flask_login import current_user

    def deco(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            if current_user.role not in roles:
                return jsonify({"error": "Insufficient permissions"}), 403
            return fn(*args, **kwargs)
        return wrapper
    return deco
