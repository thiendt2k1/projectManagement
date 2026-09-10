from datetime import datetime
from flask import Blueprint, request, jsonify, abort, current_app
from flask_login import login_required, current_user
from backend.models import db, Task, Comment, ChatMessage, Notification
from backend.routes._shared import check_and_create_mentions

tasks_comments_bp = Blueprint('tasks_comments', __name__)

@tasks_comments_bp.route('/api/tasks/<int:task_id>/comments', methods=['GET', 'POST'])
@login_required
def task_comments(task_id):
    task = Task.query.get_or_404(task_id)
    if current_user.role not in ['Admin', 'Manager'] and task.assignee_id != current_user.id and current_user not in task.co_assignees:
        abort(403)
        
    if request.method == 'POST':
        content = request.json.get('content') if request.is_json else request.form.get('content')
        if not content:
            return jsonify({"error": "Content required"}), 400
        comment = Comment(task_id=task_id, user_id=current_user.id, content=content)
        db.session.add(comment)
        db.session.commit()
        
        # Trigger @ mentions notifications
        check_and_create_mentions(content, task_id, current_user.id)
        
        return jsonify({
            "id": comment.id,
            "username": current_user.username,
            "role": current_user.role,
            "content": comment.content,
            "timestamp": comment.timestamp.strftime('%d/%m/%Y %H:%M')
        })
        
    comments = Comment.query.filter_by(task_id=task_id).order_by(Comment.timestamp.asc()).all()
    return jsonify([{
        "id": c.id,
        "username": c.user.username,
        "role": c.user.role,
        "content": c.content,
        "timestamp": c.timestamp.strftime('%d/%m/%Y %H:%M')
    } for c in comments])


@tasks_comments_bp.route('/api/comments/new')
@login_required
def get_new_comments():
    since_id = request.args.get('since_id', type=int)
    if since_id is None:
        return jsonify([])
        
    if current_user.role in ['Admin', 'Manager']:
        tasks = Task.query.filter_by(is_deleted=0).all()
    else:
        tasks = Task.query.filter(
            (Task.assignee_id == current_user.id) | 
            (Task.co_assignees.any(id=current_user.id))
        ).filter(Task.is_deleted == 0).all()
        
    task_ids = [t.id for t in tasks]
    if not task_ids:
        return jsonify([])
        
    new_comments = Comment.query.filter(
        Comment.task_id.in_(task_ids),
        Comment.id > since_id,
        Comment.user_id != current_user.id
    ).order_by(Comment.timestamp.asc()).all()
    
    return jsonify([{
        "id": c.id,
        "task_id": c.task_id,
        "task_name": c.task.name,
        "username": c.user.username,
        "content": c.content,
        "timestamp": c.timestamp.strftime('%d/%m/%Y %H:%M')
    } for c in new_comments])


@tasks_comments_bp.route('/api/chat', methods=['GET', 'POST'])
@login_required
def chat_messages():
    from backend.models import ChatMessage
    if request.method == 'POST':
        content = request.json.get('content') if request.is_json else request.form.get('content')
        if not content or not content.strip():
            return jsonify({"error": "Content required"}), 400
        msg = ChatMessage(user_id=current_user.id, content=content.strip())
        db.session.add(msg)
        db.session.commit()
        return jsonify({
            "id": msg.id,
            "username": current_user.username,
            "role": current_user.role,
            "content": msg.content,
            "timestamp": msg.timestamp.strftime('%d/%m/%Y %H:%M')
        })
        
    messages = ChatMessage.query.order_by(ChatMessage.timestamp.asc()).all()
    messages = messages[-50:]
    return jsonify([{
        "id": m.id,
        "username": m.user.username,
        "role": m.user.role,
        "content": m.content,
        "timestamp": m.timestamp.strftime('%d/%m/%Y %H:%M')
    } for m in messages])


@tasks_comments_bp.route('/api/notifications', methods=['GET'])
@login_required
def get_notifications():
    from backend.models import Notification
    
    notifications = Notification.query.filter_by(user_id=current_user.id).order_by(Notification.timestamp.desc()).all()
    
    res = []
    for n in notifications:
        res.append({
            "id": n.id,
            "sender": n.sender.username,
            "task_id": n.task_id,
            "task_name": n.task.name,
            "message": n.message,
            "timestamp": n.timestamp.strftime('%d/%m/%Y %H:%M'),
            "read_at": n.read_at.strftime('%d/%m/%Y %H:%M') if n.read_at else None
        })
    return jsonify(res)


@tasks_comments_bp.route('/api/notifications/<int:notif_id>/read', methods=['POST'])
@login_required
def read_notification(notif_id):
    from backend.models import Notification
    n = Notification.query.get_or_404(notif_id)
    if n.user_id != current_user.id:
        abort(403)
    n.read_at = datetime.now()
    db.session.commit()
    return jsonify({"status": "success"})


