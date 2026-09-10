from flask import Blueprint, request, jsonify, current_app
from flask_login import current_user
from backend.models import db, User, Task, Notification
import re


def calculate_file_hash(file_storage):
    import hashlib
    sha256 = hashlib.sha256()
    file_storage.seek(0)
    while chunk := file_storage.read(8192):
        sha256.update(chunk)
    file_storage.seek(0)
    return sha256.hexdigest()


def get_task_tree(tasks):
    by_parent = {}
    roots = []
    task_map = {t.id: t for t in tasks}

    for t in tasks:
        if t.parent_id and t.parent_id in task_map:
            by_parent.setdefault(t.parent_id, []).append(t)
        else:
            roots.append(t)

    ordered = []
    def traverse(task, depth):
        task.tree_depth = depth
        ordered.append(task)
        children = by_parent.get(task.id, [])
        children.sort(key=lambda x: x.id)
        for child in children:
            traverse(child, depth + 1)

    roots.sort(key=lambda x: x.id)
    for r in roots:
        traverse(r, 0)

    return ordered


def check_and_create_mentions(comment_content, task_id, sender_id):
    mentions = re.findall(r'@([a-zA-Z0-9_\-\.]+)', comment_content)
    if not mentions:
        return

    targets = []
    if 'everyone' in [m.lower() for m in mentions]:
        targets = User.query.filter(User.id != sender_id).all()
    else:
        for username in set(mentions):
            u = User.query.filter_by(username=username).first()
            if u and u.id != sender_id:
                targets.append(u)

    for target in targets:
        notif = Notification(
            user_id=target.id,
            sender_id=sender_id,
            task_id=task_id,
            message=f"tagged you in task chat"
        )
        db.session.add(notif)
    db.session.commit()

