import os
from flask import Blueprint, render_template, request, jsonify, redirect, url_for, flash, abort, current_app, session
from flask_login import login_user, login_required, logout_user, current_user
from werkzeug.security import generate_password_hash, check_password_hash
from itsdangerous import URLSafeTimedSerializer
from sqlalchemy.exc import IntegrityError
from backend.models import db, User
from utils.rate_limiter import rate_limit

auth_bp = Blueprint('auth', __name__)

def get_serializer():
    return URLSafeTimedSerializer(current_app.config['SECRET_KEY'])

@auth_bp.route("/register", methods=["GET","POST"])
@rate_limit(limit=5, period=600)
def register():
    if request.method == "POST":
        if request.is_json:
            data = request.json
            username = data.get("username")
            email = data.get("email")
            password = data.get("password")
            admin_code = data.get("admin_code")
        else:
            username = request.form["username"]
            email = request.form["email"]
            password = request.form["password"]
            admin_code = request.form.get("admin_code")

        env_admin_code = os.environ.get('ADMIN_CODE', 'admin*123*')
        env_manager_code = os.environ.get('MANAGER_CODE', 'manage*159*')
        if admin_code == env_admin_code:
            role = "Admin"
        elif admin_code == env_manager_code:
            role = "Manager"
        else:
            role = "Staff"

        hashed_pw = generate_password_hash(password, method="pbkdf2:sha256")

        try:
            new_user = User(username=username, email=email, password_hash=hashed_pw, role=role)
            db.session.add(new_user)
            db.session.commit()
            if request.is_json or 'application/json' in request.headers.get('Accept', ''):
                return jsonify({"status": "success", "message": "Registration successful."}), 201
            flash("Registration successful.", "success")
            return redirect(url_for("auth.login"))
        except IntegrityError:
            db.session.rollback()
            if request.is_json or 'application/json' in request.headers.get('Accept', ''):
                return jsonify({"error": "Username or Email already exists."}), 400
            flash("Username or Email already exists.", "danger")
            return redirect(url_for("auth.register"))

    # Commented out Backend HTML UI rendering
    # return render_template("register.html")
    abort(404, "Backend UI is disabled. Use the frontend Angular client.")

@auth_bp.route('/login', methods=['GET', 'POST'])
@rate_limit(limit=5, period=600)
def login():
    if request.method == 'POST':
        if request.is_json:
            data = request.json
            username = data.get('username')
            password = data.get('password')
        else:
            username = request.form.get('username')
            password = request.form.get('password')

        user = User.query.filter_by(username=username).first()
        if user and check_password_hash(user.password_hash, password):
            login_user(user)
            if 'csrf_token' not in session:
                import secrets
                session['csrf_token'] = secrets.token_hex(32)
                
            # Generate JWT Token (Expires in 72 hours = 259200 seconds)
            import time
            from utils.jwt_utils import encode_jwt
            token_payload = {
                "user_id": user.id,
                "username": user.username,
                "role": user.role,
                "exp": time.time() + 259200
            }
            jwt_token = encode_jwt(token_payload, current_app.config['SECRET_KEY'])
            
            if request.is_json or 'application/json' in request.headers.get('Accept', ''):
                return jsonify({
                    "status": "success",
                    "user": {
                        "id": user.id,
                        "username": user.username,
                        "role": user.role,
                        "email": user.email,
                        "google_connected": user.google_refresh_token is not None
                    },
                    "csrf_token": session['csrf_token'],
                    "jwt_token": jwt_token
                })
            return redirect(url_for('tasks.dashboard'))
        if request.is_json or 'application/json' in request.headers.get('Accept', ''):
            return jsonify({"error": "Invalid credentials"}), 401
        flash('Invalid credentials')
    # Commented out Backend HTML UI rendering
    # return render_template('login.html')
    abort(404, "Backend UI is disabled. Use the frontend Angular client.")

@auth_bp.route("/logout")
@login_required
def logout():
    logout_user()
    if request.is_json or 'application/json' in request.headers.get('Accept', ''):
        return jsonify({"status": "success"})
    return redirect(url_for("auth.login"))

@auth_bp.route("/reset_request", methods=["POST"])
@rate_limit(limit=5, period=600)
def reset_request():
    email = request.form.get("email")
    user = User.query.filter_by(email=email).first()
    if user:
        token = get_serializer().dumps(email, salt='password-reset-salt')
        reset_url = url_for('auth.reset_password', token=token, _external=True)
        
        # Email sending with OAuth2
        from utils.mail_utils import send_email_oauth2
        subject = "Project Management System - Reset Password"
        body_text = f"Hello,\n\nA request to reset your password was made. Click the link below to set a new password:\n{reset_url}\n\nIf you did not request this, please ignore this email.\nThis link is valid for 1 hour."
        body_html = f"<p>Hello,</p><p>A request to reset your password was made. Click the link below to set a new password:</p><p><a href='{reset_url}'>{reset_url}</a></p><p>If you did not request this, please ignore this email.</p><p>This link is valid for 1 hour.</p>"
        
        sent = send_email_oauth2(email, subject, body_text, body_html)
        if sent:
            msg = "A password reset link has been sent to your email address."
        else:
            msg = "A reset link has been generated. (Local mode: please check server logs/console output)"
        return jsonify({"message": msg})
        
    return jsonify({"message": "If an account exists with that email, a reset link has been sent."})

@auth_bp.route("/reset_password/<token>", methods=["GET", "POST"])
def reset_password(token):
    try:
        email = get_serializer().loads(token, salt='password-reset-salt', max_age=3600)
    except Exception:
        if request.method == "POST" and (request.is_json or 'application/json' in request.headers.get('Accept', '')):
            return jsonify({"error": "The reset link is invalid or has expired."}), 400
        flash("The reset link is invalid or has expired.", "danger")
        return redirect(url_for("auth.login"))
        
    if request.method == "POST":
        if request.is_json:
            password = request.json.get("password")
        else:
            password = request.form.get("password")
            
        user = User.query.filter_by(email=email).first()
        if user:
            user.password_hash = generate_password_hash(password, method="pbkdf2:sha256")
            db.session.commit()
            if request.is_json or 'application/json' in request.headers.get('Accept', ''):
                return jsonify({"status": "success", "message": "Your password has been updated! You can now log in."})
            flash("Your password has been updated! You can now log in.", "success")
            return redirect(url_for("auth.login"))
        else:
            if request.is_json or 'application/json' in request.headers.get('Accept', ''):
                return jsonify({"error": "User not found."}), 404
            flash("User not found.", "danger")
            return redirect(url_for("auth.login"))
            
    # Commented out Backend HTML UI rendering
    # return render_template("reset_password.html")
    abort(404, "Backend UI is disabled. Use the frontend Angular client.")

@auth_bp.route("/change_password", methods=["POST"])
@login_required
def change_password():
    if request.is_json:
        data = request.json
        current_pw = data.get("current_password")
        new_pw = data.get("new_password")
        confirm_pw = data.get("confirm_password")
    else:
        current_pw = request.form.get("current_password")
        new_pw = request.form.get("new_password")
        confirm_pw = request.form.get("confirm_password")
    
    if not current_pw or not new_pw or not confirm_pw:
        if request.is_json or 'application/json' in request.headers.get('Accept', ''):
            return jsonify({"error": "All password fields are required."}), 400
        flash("All password fields are required.", "danger")
        return redirect(url_for("tasks.dashboard"))
        
    if not check_password_hash(current_user.password_hash, current_pw):
        if request.is_json or 'application/json' in request.headers.get('Accept', ''):
            return jsonify({"error": "Incorrect current password."}), 400
        flash("Incorrect current password.", "danger")
        return redirect(url_for("tasks.dashboard"))
        
    if new_pw != confirm_pw:
        if request.is_json or 'application/json' in request.headers.get('Accept', ''):
            return jsonify({"error": "New passwords do not match."}), 400
        flash("New passwords do not match.", "danger")
        return redirect(url_for("tasks.dashboard"))
        
    current_user.password_hash = generate_password_hash(new_pw, method="pbkdf2:sha256")
    db.session.commit()
    if request.is_json or 'application/json' in request.headers.get('Accept', ''):
        return jsonify({"status": "success", "message": "Password updated successfully."})
    flash("Password updated successfully.", "success")
    return redirect(url_for("tasks.dashboard"))

@auth_bp.route("/promote_user/<int:user_id>", methods=["POST"])
@login_required
def promote_user(user_id):
    if current_user.role != 'Admin':
        abort(403)
        
    user = User.query.get_or_404(user_id)
    if request.is_json:
        data = request.json
        target_role = data.get("role")
        admin_code = data.get("admin_code")
    else:
        target_role = request.form.get("role")
        admin_code = request.form.get("admin_code")
    
    if target_role == "Admin":
        env_admin_code = os.environ.get('ADMIN_CODE', 'admin*123*')
        if admin_code != env_admin_code:
            if request.is_json or 'application/json' in request.headers.get('Accept', ''):
                return jsonify({"error": "Incorrect admin security code."}), 400
            flash("Incorrect admin security code.", "danger")
            return redirect(url_for("tasks.dashboard"))
            
    if target_role not in ["Staff", "Manager", "Admin"]:
        if request.is_json or 'application/json' in request.headers.get('Accept', ''):
            return jsonify({"error": "Invalid role."}), 400
        flash("Invalid role.", "danger")
        return redirect(url_for("tasks.dashboard"))
        
    user.role = target_role
    db.session.commit()
    if request.is_json or 'application/json' in request.headers.get('Accept', ''):
        return jsonify({"status": "success", "message": f"User {user.username} role updated to {target_role}."})
    flash(f"User {user.username} role updated to {target_role}.", "success")
    return redirect(url_for("tasks.dashboard"))

@auth_bp.route("/api/auth/status", methods=["GET"])
def auth_status():
    if 'csrf_token' not in session:
        import secrets
        session['csrf_token'] = secrets.token_hex(32)
    user_data = None
    jwt_token = None
    if current_user.is_authenticated:
        user_data = {
            "id": current_user.id,
            "username": current_user.username,
            "role": current_user.role,
            "email": current_user.email,
            "google_connected": current_user.google_refresh_token is not None
        }
        # Refresh the token (72 hours expiration)
        import time
        from utils.jwt_utils import encode_jwt
        token_payload = {
            "user_id": current_user.id,
            "username": current_user.username,
            "role": current_user.role,
            "exp": time.time() + 259200
        }
        jwt_token = encode_jwt(token_payload, current_app.config['SECRET_KEY'])
        
    return jsonify({
        "isAuthenticated": current_user.is_authenticated,
        "user": user_data,
        "csrf_token": session['csrf_token'],
        "jwt_token": jwt_token
    })

@auth_bp.route("/api/users", methods=["GET"])
@login_required
def get_users():
    users = User.query.all()
    return jsonify([{
        "id": u.id,
        "username": u.username,
        "email": u.email,
        "role": u.role,
        "manager_id": u.manager_id,
        "manager_username": u.manager.username if u.manager else None
    } for u in users])

@auth_bp.route("/api/admin/users", methods=["GET"])
@login_required
def admin_get_users():
    if current_user.role != 'Admin':
        abort(403)
    users = User.query.all()
    return jsonify([{
        "id": u.id,
        "username": u.username,
        "email": u.email,
        "role": u.role,
        "manager_id": u.manager_id,
        "manager_username": u.manager.username if u.manager else None,
        "department_id": u.department_id,
        "room_id": u.room_id,
    } for u in users])

@auth_bp.route("/api/admin/users", methods=["POST"])
@login_required
def admin_create_user():
    if current_user.role != 'Admin':
        abort(403)
    data = request.json or {}
    username = (data.get("username") or "").strip()
    email = (data.get("email") or "").strip()
    password = data.get("password") or ""
    role = data.get("role") or "Staff"
    if not username or not email or not password:
        return jsonify({"error": "Username, email and password are required"}), 400
    if role not in ("Admin", "Manager", "Staff"):
        return jsonify({"error": "Invalid role"}), 400
    if User.query.filter_by(username=username).first():
        return jsonify({"error": "Username already exists"}), 400
    if User.query.filter_by(email=email).first():
        return jsonify({"error": "Email already exists"}), 400
    user = User(
        username=username,
        email=email,
        password_hash=generate_password_hash(password, method="pbkdf2:sha256"),
        role=role,
        department_id=data.get("department_id") or None,
        room_id=data.get("room_id") or None,
    )
    db.session.add(user)
    db.session.commit()
    return jsonify({"status": "success", "id": user.id})

@auth_bp.route("/api/admin/users/<int:user_id>", methods=["PUT"])
@login_required
def admin_update_user(user_id):
    if current_user.role != 'Admin':
        abort(403)
    user = User.query.get_or_404(user_id)
    data = request.json or {}
    if data.get("role") in ("Admin", "Manager", "Staff"):
        user.role = data["role"]
    for field in ("department_id", "room_id", "manager_id"):
        if field in data:
            setattr(user, field, data[field] or None)
    if data.get("email"):
        user.email = data["email"].strip()
    db.session.commit()
    return jsonify({"status": "success"})

@auth_bp.route("/api/admin/users/<int:user_id>/reset_password", methods=["POST"])
@login_required
def admin_reset_password(user_id):
    if current_user.role != 'Admin':
        abort(403)
        
    data = request.json or {}
    admin_code = data.get("admin_code")
    new_password = data.get("password")
    
    env_admin_code = os.environ.get('ADMIN_CODE', 'admin*123*')
    if admin_code != env_admin_code:
        return jsonify({"error": "Invalid admin security code"}), 400
        
    user = User.query.get_or_404(user_id)
    
    import string
    import random
    auto_generated = False
    if not new_password or not new_password.strip():
        # Generate secure random password
        chars = string.ascii_letters + string.digits + "!@#$%^&*"
        new_password = ''.join(random.choice(chars) for _ in range(12))
        auto_generated = True
        
    user.password_hash = generate_password_hash(new_password.strip(), method="pbkdf2:sha256")
    db.session.commit()
    
    return jsonify({
        "status": "success",
        "message": f"Password reset successfully for {user.username}.",
        "password": new_password if auto_generated else None
    })

@auth_bp.route("/api/admin/users/<int:user_id>/delete", methods=["POST"])
@login_required
def admin_delete_user(user_id):
    if current_user.role != 'Admin':
        abort(403)
        
    data = request.json or {}
    admin_code = data.get("admin_code")
    
    env_admin_code = os.environ.get('ADMIN_CODE', 'admin*123*')
    if admin_code != env_admin_code:
        return jsonify({"error": "Invalid admin security code"}), 400
        
    user = User.query.get_or_404(user_id)
    if user.id == current_user.id:
        return jsonify({"error": "Cannot delete yourself."}), 400
        
    # Reassign tasks to the manager of this user
    # If the user has no manager, reassign to the current admin user (current_user)
    target_assignee_id = user.manager_id if user.manager_id else current_user.id
    
    # Update tasks where this user is the assignee
    from backend.models import Task
    assigned_tasks = Task.query.filter_by(assignee_id=user.id).all()
    for task in assigned_tasks:
        task.assignee_id = target_assignee_id
        
    db.session.delete(user)
    db.session.commit()
    return jsonify({"status": "success", "message": f"User {user.username} deleted. All assigned tasks returned to manager."})

@auth_bp.route("/api/admin/users/<int:manager_id>/assign_subordinates", methods=["POST"])
@login_required
def admin_assign_subordinates(manager_id):
    if current_user.role != 'Admin':
        abort(403)
        
    data = request.json or {}
    admin_code = data.get("admin_code")
    subordinate_ids = data.get("subordinate_ids", []) # list of user IDs
    
    env_admin_code = os.environ.get('ADMIN_CODE', 'admin*123*')
    if admin_code != env_admin_code:
        return jsonify({"error": "Invalid admin security code"}), 400
        
    manager = User.query.get_or_404(manager_id)
    if manager.role not in ["Admin", "Manager"]:
        return jsonify({"error": "Selected manager must have Admin or Manager role."}), 400
        
    # Set manager_id for selected users, and clear for any users who were assigned to this manager but are NOT in the list
    all_users = User.query.all()
    for u in all_users:
        if u.manager_id == manager.id and u.id not in subordinate_ids:
            u.manager_id = None
        elif u.id in subordinate_ids and u.id != manager.id:
            u.manager_id = manager.id
            
    db.session.commit()
    return jsonify({"status": "success", "message": f"Subordinates successfully assigned to {manager.username}."})
