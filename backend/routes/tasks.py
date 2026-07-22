import os
import uuid
import hashlib
from datetime import datetime
from flask import Blueprint, render_template, request, jsonify, redirect, url_for, flash, abort, send_from_directory, current_app
from flask_login import login_required, current_user
from werkzeug.utils import secure_filename
from backend.models import db, User, Task, TaskFile, Comment, Label, TaskUpdate, NotificationTrigger

tasks_bp = Blueprint('tasks', __name__)

def calculate_file_hash(file_storage):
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

@tasks_bp.route('/')
@login_required
def dashboard():
    # Commented out Backend HTML UI rendering
    # view = request.args.get('view', 'active') # active, upcoming, done, deleted
    # 
    # if current_user.role in ['Admin', 'Manager']:
    #     base_query = Task.query
    # else:
    #     base_query = Task.query.filter_by(assignee_id=current_user.id)
    # 
    # if view == 'deleted':
    #     tasks = base_query.filter_by(is_deleted=1).all()
    # elif view == 'upcoming':
    #     tasks = base_query.filter_by(is_deleted=0).filter((Task.status != 'Done') | (Task.assignment_status == 'Pending')).all()
    # elif view == 'done':
    #     tasks = base_query.filter_by(is_deleted=0, status='Done').all()
    # else: # Active
    #     if current_user.role == 'Staff':
    #         tasks = base_query.filter_by(is_deleted=0).filter(Task.assignment_status.in_(['Accepted', 'Pending'])).filter(Task.status != 'Done').all()
    #     else:
    #         tasks = base_query.filter_by(is_deleted=0).filter(Task.status != 'Done').all()
    # 
    # all_parent_tasks = Task.query.filter_by(is_deleted=0).filter(Task.status != 'Done').all()
    # tasks = get_task_tree(tasks)
    # 
    # max_comment = Comment.query.order_by(Comment.id.desc()).first()
    # max_comment_id = max_comment.id if max_comment else 0
    # 
    # return render_template("dashboard.html", tasks=tasks, parent_tasks=all_parent_tasks, 
    #                        users=User.query.all(), user=current_user, current_view=view,
    #                        max_comment_id=max_comment_id)
    abort(404, "Backend UI is disabled. Use the frontend Angular client.")

@tasks_bp.route("/create_task", methods=["POST"])
@login_required
def create_task():
    if request.is_json:
        data = request.json
        name = data.get("name")
        start_date_str = data.get("start_date")
        end_date_str = data.get("end_date")
        assignee_id = current_user.id if current_user.role == 'Staff' else data.get("assignee_id")
        parent_id = data.get("parent_id")
        notes = data.get("notes")
        co_assignee_ids = data.get("co_assignee_ids", [])
    else:
        name = request.form.get("name")
        start_date_str = request.form.get("start_date")
        end_date_str = request.form.get("end_date")
        assignee_id = current_user.id if current_user.role == 'Staff' else request.form.get("assignee_id")
        parent_id = request.form.get("parent_id")
        notes = request.form.get("notes")
        co_assignee_ids = request.form.getlist("co_assignee_ids")

    # Enforce Staff assignment validation
    if current_user.role == 'Staff':
        if assignee_id:
            target_assignee = User.query.get(assignee_id)
            if target_assignee and target_assignee.role in ['Admin', 'Manager']:
                return jsonify({"error": "Staff members cannot assign tasks to Admins or Managers."}), 400
        for uid in co_assignee_ids:
            target_co = User.query.get(uid)
            if target_co and target_co.role in ['Admin', 'Manager']:
                return jsonify({"error": "Staff members cannot assign tasks to Admins or Managers."}), 400

    assignment_status = "Accepted" if str(assignee_id) == str(current_user.id) else "Pending"

    if not start_date_str or not end_date_str:
        return jsonify({"status": "error", "message": "Start date and end date are required."}), 400

    try:
        start_date = datetime.strptime(start_date_str, "%Y-%m-%dT%H:%M") if 'T' in start_date_str else datetime.strptime(start_date_str, "%Y-%m-%d %H:%M")
        end_date = datetime.strptime(end_date_str, "%Y-%m-%dT%H:%M") if 'T' in end_date_str else datetime.strptime(end_date_str, "%Y-%m-%d %H:%M")
    except (ValueError, TypeError):
        return jsonify({"status": "error", "message": "Invalid date format. Use YYYY-MM-DDTHH:MM or YYYY-MM-DD HH:MM."}), 400

    task = Task(
        name=name,
        start_date=start_date,
        end_date=end_date,
        original_end_date=end_date,
        status="Pending",
        assignment_status=assignment_status,
        assignee_id=assignee_id,
        assigner_id=current_user.id,
        parent_id=parent_id or None,
        notes=notes,
        uuid=str(uuid.uuid4()),
        created_by_id=current_user.id,
        created_at=datetime.utcnow()
    )
    db.session.add(task)
    
    # Add co-assignees
    if co_assignee_ids:
        task.co_assignees = [User.query.get(uid) for uid in co_assignee_ids if User.query.get(uid)]
        
    db.session.commit()

    if not request.is_json:
        uploaded_files = request.files.getlist('file')
        for file in uploaded_files:
            if file and file.filename != '':
                file_hash = calculate_file_hash(file)
                existing_file = TaskFile.query.filter_by(file_hash=file_hash).first()
                if existing_file and os.path.exists(os.path.join(current_app.config['UPLOAD_FOLDER'], existing_file.filename)):
                    task_file = TaskFile(task_id=task.id, filename=existing_file.filename, file_hash=file_hash, uploader_id=current_user.id, display_name=file.filename)
                    db.session.add(task_file)
                else:
                    filename = secure_filename(file.filename)
                    unique_filename = f"{datetime.now().strftime('%Y%m%d%H%M%S')}_{filename}"
                    file.save(os.path.join(current_app.config['UPLOAD_FOLDER'], unique_filename))
                    task_file = TaskFile(task_id=task.id, filename=unique_filename, file_hash=file_hash, uploader_id=current_user.id, display_name=file.filename)
                    db.session.add(task_file)
        db.session.commit()
    
    # Set Default Notification
    default_trigger = NotificationTrigger(task_id=task.id, trigger_type='days_before', trigger_value='1')
    db.session.add(default_trigger)
    db.session.commit()

    # Trigger Telegram notifications
    try:
        from utils.telegram_utils import broadcast_task_notification
        broadcast_task_notification(task, "create", current_user.username)
    except Exception as e:
        print("[Telegram Notification] Failed to broadcast:", e)
    
    if request.is_json or 'application/json' in request.headers.get('Accept', ''):
        return jsonify({"status": "success", "task_id": task.id})
    return redirect(url_for("tasks.dashboard"))

@tasks_bp.route("/edit_task/<int:task_id>", methods=["POST"])
@login_required
def edit_task(task_id):
    task = Task.query.get_or_404(task_id)
    if current_user.role not in ["Admin", "Manager"] and task.assignee_id != current_user.id and current_user not in task.co_assignees:
        abort(403)

    if request.is_json:
        data = request.json
        name = data.get("name")
        start_date_str = data.get("start_date")
        end_date_str = data.get("end_date")
        notes = data.get("notes")
        progress = int(data.get("progress", 0))
        assignee_id = data.get("assignee_id")
        parent_id = data.get("parent_id")
        co_assignee_ids = data.get("co_assignee_ids", [])
    else:
        name = request.form.get("name")
        start_date_str = request.form.get("start_date")
        end_date_str = request.form.get("end_date")
        notes = request.form.get("notes")
        progress = int(request.form.get("progress", 0))
        assignee_id = request.form.get("assignee_id")
        parent_id = request.form.get("parent_id")
        co_assignee_ids = request.form.getlist("co_assignee_ids")

    # Enforce Staff assignment validation
    if current_user.role == 'Staff':
        if assignee_id:
            target_assignee = User.query.get(assignee_id)
            if target_assignee and target_assignee.role in ['Admin', 'Manager']:
                return jsonify({"error": "Staff members cannot assign tasks to Admins or Managers."}), 400
        for uid in co_assignee_ids:
            target_co = User.query.get(uid)
            if target_co and target_co.role in ['Admin', 'Manager']:
                return jsonify({"error": "Staff members cannot assign tasks to Admins or Managers."}), 400

    if not start_date_str or not end_date_str:
        return jsonify({"status": "error", "message": "Start date and end date are required."}), 400

    try:
        start_date = datetime.strptime(start_date_str, "%Y-%m-%dT%H:%M") if 'T' in start_date_str else datetime.strptime(start_date_str, "%Y-%m-%d %H:%M")
        end_date = datetime.strptime(end_date_str, "%Y-%m-%dT%H:%M") if 'T' in end_date_str else datetime.strptime(end_date_str, "%Y-%m-%d %H:%M")
    except (ValueError, TypeError):
        return jsonify({"status": "error", "message": "Invalid date format. Use YYYY-MM-DDTHH:MM or YYYY-MM-DD HH:MM."}), 400

    task.name = name
    task.start_date = start_date
    task.end_date = end_date
    task.notes = notes
    task.progress = progress
    task.modified_by_id = current_user.id
    task.modified_at = datetime.utcnow()
    if assignee_id:
        task.assignee_id = assignee_id
        
    # Prevent self-parent assignment
    if parent_id and int(parent_id) != task.id:
        task.parent_id = parent_id
    elif parent_id == "" or parent_id is None:
        task.parent_id = None
        
    # Update co-assignees
    task.co_assignees = [User.query.get(uid) for uid in co_assignee_ids if User.query.get(uid)]

    if progress == 0:
        task.status = "Pending"
    elif progress == 100:
        task.status = "Done"
    else:
        task.status = "Working"

    if task.status == "Done":
        for sub in task.subtasks:
            if sub.status != "Done":
                sub.status = "Incomplete"

    if not request.is_json:
        uploaded_files = request.files.getlist('file')
        for file in uploaded_files:
            if file and file.filename != '':
                file_hash = calculate_file_hash(file)
                
                # Check for duplicate filename in this task
                existing_file = TaskFile.query.filter_by(task_id=task.id, filename=file.filename).first()
                if existing_file:
                    name_parts = os.path.splitext(file.filename)
                    timestamp = datetime.now().strftime('%Y%m%d%H%M%S')
                    filename = f"{name_parts[0]}_{current_user.username}_{timestamp}{name_parts[1]}"
                else:
                    filename = file.filename
                    
                filename = secure_filename(filename)
                unique_filename = f"{datetime.now().strftime('%Y%m%d%H%M%S')}_{filename}"
                file.save(os.path.join(current_app.config['UPLOAD_FOLDER'], unique_filename))
                task_file = TaskFile(task_id=task.id, filename=unique_filename, file_hash=file_hash, uploader_id=current_user.id)
                db.session.add(task_file)

    db.session.commit()

    # Trigger Telegram notifications
    try:
        from utils.telegram_utils import broadcast_task_notification
        broadcast_task_notification(task, "status_update", current_user.username)
    except Exception as e:
        print("[Telegram Notification] Failed to broadcast update:", e)

    if request.is_json or 'application/json' in request.headers.get('Accept', ''):
        return jsonify({"status": "success"})
    return redirect(url_for("tasks.dashboard"))

@tasks_bp.route("/toggle_done/<int:task_id>", methods=["POST"])
@login_required
def toggle_done(task_id):
    task = Task.query.get_or_404(task_id)
    if current_user.role not in ["Admin", "Manager"] and task.assignee_id != current_user.id:
        abort(403)
    if task.status == "Done":
        task.status = "Working"
        task.progress = 90
    else:
        task.status = "Done"
        task.progress = 100
        for sub in task.subtasks:
            if sub.status != "Done":
                sub.status = "Incomplete"
                
    db.session.commit()
    try:
        from utils.telegram_utils import broadcast_task_notification
        broadcast_task_notification(task, "status_update", current_user.username)
    except Exception as e:
        print("[Telegram Notification] Failed to broadcast update:", e)
        
    if request.is_json or 'application/json' in request.headers.get('Accept', ''):
        return jsonify({"status": "success", "progress": task.progress, "task_status": task.status})
    return redirect(url_for("tasks.dashboard"))

@tasks_bp.route("/assignment_action/<int:task_id>/<action>", methods=["POST"])
@login_required
def assignment_action(task_id, action):
    task = Task.query.get_or_404(task_id)
    if task.assignee_id == current_user.id:
        task.assignment_status = "Accepted" if action == "accept" else "Rejected"
        db.session.commit()
    if request.is_json or 'application/json' in request.headers.get('Accept', ''):
        return jsonify({"status": "success", "assignment_status": task.assignment_status})
    return redirect(url_for("tasks.dashboard"))

@tasks_bp.route('/uploads/<filename>')
@login_required
def download_file(filename):
    return send_from_directory(current_app.config['UPLOAD_FOLDER'], filename, as_attachment=True)

@tasks_bp.route("/mark_done/<int:task_id>", methods=["POST"])
@login_required
def mark_done(task_id):
    task = Task.query.get_or_404(task_id)
    if current_user.role not in ["Admin", "Manager"] and task.assignee_id != current_user.id:
        abort(403)
    task.status = "Done"
    task.progress = 100
    db.session.commit()
    if request.is_json or 'application/json' in request.headers.get('Accept', ''):
        return jsonify({"status": "success"})
    return redirect(url_for("tasks.dashboard"))

@tasks_bp.route('/delete_task/<int:task_id>', methods=['POST'])
@login_required
def delete_task(task_id):
    task = Task.query.get_or_404(task_id)
    
    if request.is_json:
        data = request.json
        admin_code = data.get('admin_code')
        delete_subtasks = data.get("delete_subtasks", "no")
    else:
        admin_code = request.form.get('admin_code')
        delete_subtasks = request.form.get("delete_subtasks", "no")

    if current_user.role == 'Admin' and admin_code != os.environ.get('ADMIN_CODE', 'admin*123*'):
        if request.is_json or 'application/json' in request.headers.get('Accept', ''):
            return jsonify({"error": "Action denied: Invalid Admin Security Code."}), 400
        flash("Action denied: Invalid Admin Security Code.", "danger")
        return redirect(url_for('tasks.dashboard'))
    elif task.assignee_id != current_user.id and current_user.role != 'Manager' and current_user.role != 'Admin':
        abort(403) 
        
    def soft_delete_recursive(t):
        t.is_deleted = 1
        for sub in t.subtasks:
            soft_delete_recursive(sub)
            
    if delete_subtasks == "yes":
        soft_delete_recursive(task)
    else:
        # Promote subtasks to the parent of the deleted task (or root)
        for sub in task.subtasks:
            sub.parent_id = task.parent_id
        task.is_deleted = 1
        
    db.session.commit()
    if request.is_json or 'application/json' in request.headers.get('Accept', ''):
        return jsonify({"status": "success"})
    flash("Task soft deleted successfully.", "success")
    return redirect(url_for('tasks.dashboard'))

@tasks_bp.route("/restore_task/<int:task_id>", methods=["POST"])
@login_required
def restore_task(task_id):
    task = Task.query.get_or_404(task_id)
    if current_user.role not in ["Admin", "Manager"] and task.assignee_id != current_user.id:
        abort(403)
        
    task.is_deleted = 0
    db.session.commit()
    if request.is_json or 'application/json' in request.headers.get('Accept', ''):
        return jsonify({"status": "success"})
    flash("Task restored successfully.", "success")
    return redirect(url_for("tasks.dashboard", view="deleted"))

# --- API ROUTES ---
@tasks_bp.route('/api/tasks/list')
@login_required
def get_tasks_list():
    view = request.args.get('view', 'active') # active, upcoming, done, deleted
    
    if current_user.role in ['Admin', 'Manager']:
        base_query = Task.query
    else:
        base_query = Task.query.filter(
            (Task.assignee_id == current_user.id) | 
            (Task.co_assignees.any(id=current_user.id))
        )

    if view == 'deleted':
        tasks = base_query.filter_by(is_deleted=1).all()
    elif view == 'done':
        tasks = base_query.filter_by(is_deleted=0, status='Done').all()
    else: # Active (fallback for 'upcoming' as well)
        if current_user.role == 'Staff':
            tasks = base_query.filter_by(is_deleted=0).filter(Task.assignment_status.in_(['Accepted', 'Pending'])).filter(Task.status != 'Done').all()
        else:
            tasks = base_query.filter_by(is_deleted=0).filter(Task.status != 'Done').all()

    # Sort tasks tree
    tasks = get_task_tree(tasks)
    
    return jsonify([{
        "id": t.id,
        "name": t.name,
        "start_date": t.start_date.strftime('%Y-%m-%dT%H:%M'),
        "end_date": t.end_date.strftime('%Y-%m-%dT%H:%M'),
        "original_end_date": t.original_end_date.strftime('%Y-%m-%dT%H:%M'),
        "status": t.status,
        "progress": t.progress,
        "notes": t.notes or "",
        "is_deleted": t.is_deleted,
        "uuid": t.uuid,
        "created_at": t.created_at.strftime('%d/%m/%Y %H:%M') if t.created_at else None,
        "created_by": t.created_by.username if t.created_by else None,
        "modified_at": t.modified_at.strftime('%d/%m/%Y %H:%M') if t.modified_at else None,
        "modified_by": t.modified_by.username if t.modified_by else None,
        "assignment_status": t.assignment_status,
        "assignee_id": t.assignee_id,
        "assignee": t.assignee.username if t.assignee else None,
        "co_assignees": [{"id": u.id, "username": u.username} for u in t.co_assignees],
        "assigner_id": t.assigner_id,
        "parent_id": t.parent_id,
        "parent_name": t.parent.name if t.parent else None,
        "tree_depth": getattr(t, 'tree_depth', 0),
        "files": [{"id": f.id, "filename": f.filename, "display_name": f.display_name or f.filename.split('_', 1)[-1], "uploader": f.uploader.username if f.uploader else "System"} for f in t.files]
    } for t in tasks])

@tasks_bp.route('/api/tasks')
@login_required
def get_tasks():
    if current_user.role == 'Staff':
        tasks = Task.query.filter(
            (Task.assignee_id == current_user.id) | 
            (Task.co_assignees.any(id=current_user.id))
        ).filter(Task.is_deleted == 0).all()
    else:
        tasks = Task.query.filter_by(is_deleted=0).all()

    task_data = []
    for t in tasks:
        is_overdue = t.end_date > t.original_end_date
        css_class = "bar-danger" if is_overdue else "bar-working"
        
        task_data.append({
            "id": str(t.id),
            "name": t.name,
            "start": t.start_date.strftime('%Y-%m-%d %H:%M'),
            "end": t.end_date.strftime('%Y-%m-%d %H:%M'),
            "progress": t.progress,
            "custom_class": css_class,
            "dependencies": str(t.parent_id) if t.parent_id else "",
            "custom_data": {
                "original_deadline": t.original_end_date.strftime('%d/%m/%Y %H:%M')
            }
        })
    return jsonify(task_data)

@tasks_bp.route('/api/tasks/<int:task_id>')
@login_required
def get_task_details(task_id):
    task = Task.query.get_or_404(task_id)
    if current_user.role not in ['Admin', 'Manager'] and task.assignee_id != current_user.id and current_user not in task.co_assignees:
        abort(403)
        
    active_subtasks = [s for s in task.subtasks if s.is_deleted == 0]
        
    return jsonify({
        "id": task.id,
        "uuid": task.uuid,
        "created_at": task.created_at.strftime('%d/%m/%Y %H:%M') if task.created_at else None,
        "created_by": task.created_by.username if task.created_by else None,
        "modified_at": task.modified_at.strftime('%d/%m/%Y %H:%M') if task.modified_at else None,
        "modified_by": task.modified_by.username if task.modified_by else None,
        "name": task.name,
        "notes": task.notes or "",
        "start": task.start_date.strftime('%Y-%m-%dT%H:%M'),
        "end": task.end_date.strftime('%Y-%m-%dT%H:%M'),
        "status": task.status,
        "progress": task.progress,
        "assignee_id": task.assignee_id,
        "assignee": task.assignee.username if task.assignee else "None",
        "co_assignees": [{"id": u.id, "username": u.username} for u in task.co_assignees],
        "files": [{"id": f.id, "filename": f.filename, "display_name": f.display_name or f.filename.split('_', 1)[-1], "uploader": f.uploader.username if f.uploader else "System"} for f in task.files],
        "parent_id": task.parent_id,
        "parent_name": task.parent.name if task.parent else "None",
        "has_subtasks": len(active_subtasks) > 0
    })

@tasks_bp.route('/api/tasks/<int:task_id>/comments', methods=['GET', 'POST'])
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

@tasks_bp.route('/api/comments/new')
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

@tasks_bp.route('/update_dates', methods=['POST'])
@login_required
def update_dates():
    data = request.json
    task = Task.query.get(data['task_id'])
    if task and (current_user.role in ['Admin', 'Manager'] or task.assignee_id == current_user.id):
        task.start_date = datetime.strptime(data['start'], '%Y-%m-%d %H:%M:%S')
        task.end_date = datetime.strptime(data['end'], '%Y-%m-%d %H:%M:%S')
        db.session.commit()
        return jsonify({"status": "success"})
    return jsonify({"status": "unauthorized"}), 403

@tasks_bp.route('/api/tasks/<int:task_id>/update_field', methods=['POST'])
@login_required
def update_task_field(task_id):
    task = Task.query.get_or_404(task_id)
    if current_user.role not in ['Admin', 'Manager'] and task.assignee_id != current_user.id:
        abort(403)
        
    data = request.get_json()
    field = data.get('field')
    value = data.get('value')
    
    if field == 'name':
        if not value or not value.strip():
            return jsonify({"status": "error", "message": "Name cannot be empty"}), 400
        task.name = value.strip()
    elif field == 'notes':
        task.notes = value
    elif field == 'progress':
        try:
            progress = int(value)
            if not (0 <= progress <= 100):
                return jsonify({"status": "error", "message": "Progress must be between 0 and 100"}), 400
            task.progress = progress
            if progress == 0:
                task.status = "Pending"
            elif progress == 100:
                task.status = "Done"
            else:
                task.status = "Working"
                
            if task.status == "Done":
                for sub in task.subtasks:
                    if sub.status != "Done":
                        sub.status = "Incomplete"
        except ValueError:
            return jsonify({"status": "error", "message": "Invalid progress value"}), 400
    elif field == 'parent_id':
        if value == '' or value is None:
            task.parent_id = None
        else:
            try:
                parent_id = int(value)
                if parent_id == task.id:
                    return jsonify({"status": "error", "message": "A task cannot be its own parent"}), 400
                
                parent = Task.query.get(parent_id)
                if not parent or parent.is_deleted == 1:
                    return jsonify({"status": "error", "message": "Parent task not found"}), 400
                
                # Cycle check
                curr = parent
                while curr is not None:
                    if curr.id == task.id:
                        return jsonify({"status": "error", "message": "Cycle detected: cannot make a descendant the parent"}), 400
                    curr = curr.parent
                
                task.parent_id = parent_id
            except ValueError:
                return jsonify({"status": "error", "message": "Invalid parent task ID"}), 400
    else:
        return jsonify({"status": "error", "message": "Invalid field"}), 400
        
    task.modified_by_id = current_user.id
    task.modified_at = datetime.utcnow()
    db.session.commit()
    return jsonify({"status": "success"})

@tasks_bp.route("/api/tasks/<int:task_id>/upload_document", methods=["POST"])
@login_required
def upload_document(task_id):
    task = Task.query.get_or_404(task_id)
    if current_user.role not in ["Admin", "Manager"] and task.assignee_id != current_user.id and current_user not in task.co_assignees:
        abort(403)
        
    uploaded_files = request.files.getlist('file')
    for file in uploaded_files:
        if file and file.filename != '':
            file_hash = calculate_file_hash(file)
            
            # Check for duplicate filename in this task
            existing_file = TaskFile.query.filter_by(task_id=task.id, filename=file.filename).first()
            if existing_file:
                name_parts = os.path.splitext(file.filename)
                timestamp = datetime.now().strftime('%Y%m%d%H%M%S')
                filename = f"{name_parts[0]}_{current_user.username}_{timestamp}{name_parts[1]}"
            else:
                filename = file.filename
                
            filename = secure_filename(filename)
            unique_filename = f"{datetime.now().strftime('%Y%m%d%H%M%S')}_{filename}"
            file.save(os.path.join(current_app.config['UPLOAD_FOLDER'], unique_filename))
            task_file = TaskFile(task_id=task.id, filename=unique_filename, file_hash=file_hash, uploader_id=current_user.id, display_name=file.filename)
            db.session.add(task_file)
            
    db.session.commit()
    return jsonify({
        "status": "success",
        "files": [{"id": f.id, "filename": f.filename, "display_name": f.display_name or f.filename.split('_', 1)[-1], "uploader": f.uploader.username if f.uploader else "System"} for f in task.files]
    })

@tasks_bp.route('/api/users')
@login_required
def get_users():
    users = User.query.all()
    return jsonify([{
        "id": u.id,
        "username": u.username,
        "role": u.role,
        "email": u.email,
        "manager_id": u.manager_id,
        "manager_username": u.manager.username if u.manager else None
    } for u in users])

@tasks_bp.route('/api/chat', methods=['GET', 'POST'])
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

def check_and_create_mentions(comment_content, task_id, sender_id):
    import re
    from backend.models import db, User, Notification
    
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

@tasks_bp.route("/api/tasks/<int:task_id>/delete_file/<int:file_id>", methods=["POST"])
@login_required
def delete_task_file(task_id, file_id):
    task = Task.query.get_or_404(task_id)
    if current_user.role not in ["Admin", "Manager"] and task.assignee_id != current_user.id and current_user not in task.co_assignees:
        abort(403)
        
    from backend.models import TaskFile
    file_record = TaskFile.query.get_or_404(file_id)
    
    # Privilege check: only the uploader, or Admin/Manager, or task owner can delete this file
    if current_user.role not in ["Admin", "Manager"] and task.assignee_id != current_user.id:
        if file_record.uploader_id and file_record.uploader_id != current_user.id:
            return jsonify({"error": "You do not have permission to delete this file. Only the file owner can delete it."}), 403
            
    # Delete file from disk
    file_path = os.path.join(current_app.config['UPLOAD_FOLDER'], file_record.filename)
    if os.path.exists(file_path):
        try:
            os.remove(file_path)
        except Exception:
            pass
            
    db.session.delete(file_record)
    db.session.commit()
    return jsonify({"status": "success", "message": "File deleted successfully."})

@tasks_bp.route('/api/notifications', methods=['GET'])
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

@tasks_bp.route('/api/notifications/<int:notif_id>/read', methods=['POST'])
@login_required
def read_notification(notif_id):
    from backend.models import Notification
    n = Notification.query.get_or_404(notif_id)
    if n.user_id != current_user.id:
        abort(403)
    n.read_at = datetime.now()
    db.session.commit()
    return jsonify({"status": "success"})

import json
import urllib.request
import urllib.parse
import time

@tasks_bp.route('/api/calendar/export', methods=['GET'])
@login_required
def export_calendar_ics():
    # Return user's active tasks in .ics format
    if current_user.role == 'Staff':
        tasks = Task.query.filter(
            (Task.assignee_id == current_user.id) | 
            (Task.co_assignees.any(id=current_user.id))
        ).filter(Task.is_deleted == 0).all()
    else:
        tasks = Task.query.filter_by(is_deleted=0).all()

    ics_lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//Hospital 115//Project Management System//EN",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH"
    ]
    
    for t in tasks:
        # Format dates in UTC/local ISOBasic format (YYYYMMDDTHHMMSS)
        start_fmt = t.start_date.strftime("%Y%m%dT%H%M%S")
        end_fmt = t.end_date.strftime("%Y%m%dT%H%M%S")
        now_fmt = datetime.now().strftime("%Y%m%dT%H%M%S")
        
        ics_lines.extend([
            "BEGIN:VEVENT",
            f"UID:task_{t.id}@pm.hospital115.vn",
            f"DTSTAMP:{now_fmt}",
            f"DTSTART:{start_fmt}",
            f"DTEND:{end_fmt}",
            f"SUMMARY:{t.name}",
            f"DESCRIPTION:{t.notes or ''}",
            "STATUS:CONFIRMED",
            "END:VEVENT"
        ])
        
    ics_lines.append("END:VCALENDAR")
    
    response_body = "\r\n".join(ics_lines)
    return current_app.response_class(
        response_body,
        mimetype='text/calendar',
        headers={"Content-Disposition": "attachment;filename=calendar.ics"}
    )

@tasks_bp.route('/api/auth/google', methods=['GET'])
@login_required
def google_auth_redirect():
    # Google OAuth client config
    client_id = os.environ.get("GOOGLE_CALENDAR_CLIENT_ID")
    redirect_uri = os.environ.get("GOOGLE_CALENDAR_REDIRECT_URI", "http://localhost:5000/api/auth/google/callback")
    
    if not client_id:
        # Fallback to a mock OAuth completion screen for developers/local setups
        print("[Google Calendar] Client ID missing. Redirecting to mock OAuth flow.")
        mock_callback_url = url_for("tasks.google_auth_callback", code="mock_dev_code_42", state=str(current_user.id))
        return redirect(mock_callback_url)
        
    params = {
        "client_id": client_id,
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "scope": "https://www.googleapis.com/auth/calendar.events",
        "access_type": "offline",
        "prompt": "consent",
        "state": str(current_user.id)
    }
    
    url = "https://accounts.google.com/o/oauth2/v2/auth?" + urllib.parse.urlencode(params)
    return redirect(url)

@tasks_bp.route('/api/auth/google/callback', methods=['GET'])
def google_auth_callback():
    code = request.args.get('code')
    state = request.args.get('state')
    
    if not code or not state:
        return "Missing code or state.", 400
        
    user = User.query.get(int(state))
    if not user:
        return "User not found.", 404
        
    if code == "mock_dev_code_42":
        user.google_access_token = "mock_access_token_value"
        user.google_refresh_token = "mock_refresh_token_value"
        user.google_token_expiry = datetime.fromtimestamp(time.time() + 3600000) # long time expiry
        db.session.commit()
        frontend_url = os.environ.get("FRONTEND_URL", "http://localhost:4200/dashboard")
        return redirect(frontend_url)

    client_id = os.environ.get("GOOGLE_CALENDAR_CLIENT_ID")
    client_secret = os.environ.get("GOOGLE_CALENDAR_CLIENT_SECRET")
    redirect_uri = os.environ.get("GOOGLE_CALENDAR_REDIRECT_URI", "http://localhost:5000/api/auth/google/callback")
    
    # Request tokens from Google
    url = "https://oauth2.googleapis.com/token"
    params = {
        "code": code,
        "client_id": client_id,
        "client_secret": client_secret,
        "redirect_uri": redirect_uri,
        "grant_type": "authorization_code"
    }
    data = urllib.parse.urlencode(params).encode("utf-8")
    req = urllib.request.Request(url, data=data)
    
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            token_data = json.loads(resp.read().decode("utf-8"))
            
            user.google_access_token = token_data.get("access_token")
            if token_data.get("refresh_token"):
                user.google_refresh_token = token_data.get("refresh_token")
                
            expires_in = token_data.get("expires_in", 3600)
            user.google_token_expiry = datetime.fromtimestamp(time.time() + expires_in)
            db.session.commit()
    except Exception as e:
        print("[Google OAuth] Exchange failed:", e)
        
    frontend_url = os.environ.get("FRONTEND_URL", "http://localhost:4200/dashboard")
    return redirect(frontend_url)

def refresh_google_access_token(user):
    """Refresh user Google OAuth access token if expired."""
    if not user.google_refresh_token:
        return None
        
    if user.google_refresh_token == "mock_refresh_token_value":
        return "mock_access_token_value"
        
    if user.google_token_expiry and user.google_token_expiry > datetime.now():
        return user.google_access_token
        
    client_id = os.environ.get("GOOGLE_CALENDAR_CLIENT_ID")
    client_secret = os.environ.get("GOOGLE_CALENDAR_CLIENT_SECRET")
    
    url = "https://oauth2.googleapis.com/token"
    params = {
        "client_id": client_id,
        "client_secret": client_secret,
        "refresh_token": user.google_refresh_token,
        "grant_type": "refresh_token"
    }
    data = urllib.parse.urlencode(params).encode("utf-8")
    req = urllib.request.Request(url, data=data)
    
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            token_data = json.loads(resp.read().decode("utf-8"))
            user.google_access_token = token_data.get("access_token")
            expires_in = token_data.get("expires_in", 3600)
            user.google_token_expiry = datetime.fromtimestamp(time.time() + expires_in)
            db.session.commit()
            return user.google_access_token
    except Exception as e:
        print("[Google OAuth] Refresh token failed:", e)
        return None

@tasks_bp.route('/api/calendar/sync', methods=['POST'])
@login_required
def sync_google_calendar():
    # Sync active tasks to user's Google Calendar
    access_token = refresh_google_access_token(current_user)
    if not access_token:
        return jsonify({"error": "Google Calendar not connected. Please log in first."}), 401
        
    # Fetch active tasks
    if current_user.role == 'Staff':
        tasks = Task.query.filter(
            (Task.assignee_id == current_user.id) | 
            (Task.co_assignees.any(id=current_user.id))
        ).filter(Task.is_deleted == 0).all()
    else:
        tasks = Task.query.filter_by(is_deleted=0).all()
        
    sync_count = 0
    for t in tasks:
        if access_token == "mock_access_token_value":
            print(f"[Google Calendar Sync Mock] Synced task {t.id} ({t.name}) successfully to Google.")
            sync_count += 1
            continue
            
        # Format start & end date to ISO 8601 with offset
        start_iso = t.start_date.isoformat() + "Z"
        end_iso = t.end_date.isoformat() + "Z"
        
        # Build event payload
        event = {
            "summary": t.name,
            "description": f"Hospital 115 Task System.\nNotes: {t.notes or ''}",
            "start": {"dateTime": start_iso, "timeZone": "UTC"},
            "end": {"dateTime": end_iso, "timeZone": "UTC"},
            "id": f"hosp115task{t.id}a"
        }
        
        url = "https://www.googleapis.com/calendar/v3/calendars/primary/events"
        req = urllib.request.Request(
            url,
            data=json.dumps(event).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {access_token}",
                "Content-Type": "application/json"
            },
            method="POST"
        )
        
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                sync_count += 1
        except urllib.error.HTTPError as he:
            # If event already exists, update (PUT) it instead
            if he.code == 409:
                update_url = f"{url}/{event['id']}"
                req_update = urllib.request.Request(
                    update_url,
                    data=json.dumps(event).encode("utf-8"),
                    headers={
                        "Authorization": f"Bearer {access_token}",
                        "Content-Type": "application/json"
                    },
                    method="PUT"
                )
                try:
                    with urllib.request.urlopen(req_update, timeout=10):
                        sync_count += 1
                except Exception as ue:
                    print(f"Failed to update task {t.id}: {ue}")
            else:
                print(f"HTTPError on sync task {t.id}: {he.read().decode('utf-8')}")
        except Exception as e:
            print(f"Failed to sync task {t.id}: {e}")
            
    return jsonify({"status": "success", "synced_count": sync_count})

@tasks_bp.route("/api/tasks/<int:task_id>/rename_file/<int:file_id>", methods=["POST"])
@login_required
def rename_file(task_id, file_id):
    task = Task.query.get_or_404(task_id)
    if current_user.role not in ["Admin", "Manager"] and task.assignee_id != current_user.id and current_user not in task.co_assignees:
        abort(403)
        
    from backend.models import TaskFile
    file_record = TaskFile.query.get_or_404(file_id)
    
    # IDOR hardening: Verify that the file belongs to the specified task
    if file_record.task_id != task.id:
        return jsonify({"error": "File does not belong to this task."}), 400
        
    data = request.json if request.is_json else request.form
    new_name = data.get("new_name", "").strip()
    
    if not new_name:
        return jsonify({"error": "Filename cannot be empty."}), 400
        
    # Enforce file extension preservation for safety
    orig_ext = os.path.splitext(file_record.display_name or file_record.filename)[1]
    new_ext = os.path.splitext(new_name)[1]
    if not new_ext or new_ext.lower() != orig_ext.lower():
        new_name += orig_ext
        
    secured_name = secure_filename(new_name)
    if not secured_name or secured_name in [".", ".."]:
        return jsonify({"error": "Invalid filename structure."}), 400
        
    file_record.display_name = secured_name
    db.session.commit()
    return jsonify({"status": "success", "display_name": file_record.display_name})

@tasks_bp.route("/api/auth/google/disconnect", methods=["POST"])
@login_required
def disconnect_google():
    current_user.google_refresh_token = None
    current_user.google_access_token = None
    current_user.google_token_expiry = None
    db.session.commit()
    return jsonify({"status": "success"})

