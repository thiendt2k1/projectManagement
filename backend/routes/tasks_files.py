import os
from datetime import datetime
from flask import Blueprint, request, jsonify, abort, send_from_directory, current_app
from flask_login import login_required, current_user
from werkzeug.utils import secure_filename
from backend.models import db, Task, TaskFile
from backend.routes._shared import calculate_file_hash

tasks_files_bp = Blueprint('tasks_files', __name__)

@tasks_files_bp.route('/uploads/<filename>')
@login_required
def download_file(filename):
    return send_from_directory(current_app.config['UPLOAD_FOLDER'], filename, as_attachment=True)


@tasks_files_bp.route("/api/tasks/<int:task_id>/upload_document", methods=["POST"])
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


@tasks_files_bp.route("/api/tasks/<int:task_id>/delete_file/<int:file_id>", methods=["POST"])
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


@tasks_files_bp.route("/api/tasks/<int:task_id>/rename_file/<int:file_id>", methods=["POST"])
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


