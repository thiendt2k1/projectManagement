import os
import uuid
from datetime import datetime
from flask import Blueprint, request, jsonify, redirect, url_for, flash, abort, current_app
from flask_login import login_required, current_user
from backend.models import db, User, Task, TaskFile, Label, TaskUpdate, NotificationTrigger
from backend.routes._shared import calculate_file_hash, get_task_tree, check_and_create_mentions

tasks_bp = Blueprint('tasks', __name__)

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
    elif field == 'status':
        if value not in ["Pending", "Working", "Done", "Incomplete"]:
            return jsonify({"status": "error", "message": "Invalid status"}), 400
        task.status = value
        if value == "Done":
            task.progress = 100
            for sub in task.subtasks:
                if sub.status != "Done":
                    sub.status = "Incomplete"
        elif value == "Pending" and task.progress == 100:
            task.progress = 0
        elif value == "Working" and task.progress in (0, 100):
            task.progress = 50
    elif field == 'notes':
        task.notes = value
    elif field == 'assignee_id':
        if value:
            user = db.session.get(User, value)
            if not user:
                return jsonify({"status": "error", "message": "Assignee not found"}), 400
            task.assignee_id = value
            if task.assignee_id != current_user.id and task.assigner_id != current_user.id:
                task.assignment_status = "Pending"
        else:
            task.assignee_id = None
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


