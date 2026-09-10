import os
import sys
import secrets

# Add the project root to python path so backend.* and utils.* can be imported cleanly
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from flask import Flask, session, request, abort
from backend.config import Config
from backend.models import db, User
from flask_login import LoginManager

app = Flask(__name__)
app.config.from_object(Config)

# Initialize Extensions
db.init_app(app)

login_manager = LoginManager(app)
login_manager.login_view = 'auth.login'

from utils.jwt_utils import decode_jwt

@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

@login_manager.request_loader
def load_user_from_request(request):
    # 1. Try to load user from Authorization header
    auth_header = request.headers.get('Authorization')
    if auth_header and auth_header.startswith('Bearer '):
        token = auth_header.split(" ")[1]
        payload = decode_jwt(token, app.config['SECRET_KEY'])
        if payload and 'user_id' in payload:
            user = User.query.get(payload['user_id'])
            if user:
                return user

    # 2. Try to load user from session (fallback)
    user_id = session.get('_user_id')
    if user_id:
        return User.query.get(int(user_id))

    return None


# CSRF Context Processor
@app.context_processor
def inject_csrf_token():
    if 'csrf_token' not in session:
        session['csrf_token'] = secrets.token_hex(32)
    return dict(csrf_token=session['csrf_token'])

# Global CSRF Middleware to protect against session hijacking and CSRF attacks
@app.before_request
def csrf_protect():
    if request.method in ["POST", "PUT", "DELETE", "PATCH"]:
        # Exclude public auth endpoints from CSRF check to bootstrap Angular authentication
        if request.path in ["/login", "/register", "/reset_request"] or request.path.startswith("/reset_password/"):
            return

        session_token = session.get('csrf_token')
        
        # Check from Form payload
        token = request.form.get('csrf_token')
        
        # Check from Headers (AJAX/Fetch requests)
        if not token:
            token = request.headers.get('X-CSRF-Token')
            
        # Check from JSON payload
        if not token and request.is_json:
            token = request.json.get('csrf_token') if isinstance(request.json, dict) else None
            
        if not session_token or not token or not secrets.compare_digest(session_token, token):
            abort(400, "CSRF token missing or incorrect.")

# Register Blueprints
from backend.routes.auth import auth_bp
from backend.routes.tasks_crud import tasks_bp
from backend.routes.tasks_files import tasks_files_bp
from backend.routes.tasks_comments import tasks_comments_bp
from backend.routes.tasks_integrations import tasks_integrations_bp
from backend.routes.departments import dept_bp
from backend.routes.kpi import kpi_bp

app.register_blueprint(auth_bp)
app.register_blueprint(tasks_bp)
app.register_blueprint(tasks_files_bp)
app.register_blueprint(tasks_comments_bp)
app.register_blueprint(tasks_integrations_bp)
app.register_blueprint(dept_bp)
app.register_blueprint(kpi_bp)

# Migration and database setup helper
def run_migrations():
    with app.app_context():
        db.create_all()

        # Dialect-safe column additions using Inspector
        from sqlalchemy import inspect as sa_inspect, Column, String, Integer
        inspector = sa_inspect(db.engine)

        # Add file_hash column to task_file if missing
        task_file_cols = [c['name'] for c in inspector.get_columns('task_file')]
        if 'file_hash' not in task_file_cols:
            with db.engine.connect() as conn:
                conn.execute(db.text(
                    "ALTER TABLE task_file ADD file_hash VARCHAR2(64)"
                    if db.engine.dialect.name == 'oracle'
                    else "ALTER TABLE task_file ADD COLUMN file_hash VARCHAR(64)"
                ))
                conn.commit()

        # Add uploader_id column to task_file if missing
        if 'uploader_id' not in task_file_cols:
            with db.engine.connect() as conn:
                conn.execute(db.text(
                    "ALTER TABLE task_file ADD uploader_id NUMBER"
                    if db.engine.dialect.name == 'oracle'
                    else "ALTER TABLE task_file ADD COLUMN uploader_id INTEGER"
                ))
                conn.commit()

        # Add display_name column to task_file if missing
        if 'display_name' not in task_file_cols:
            with db.engine.connect() as conn:
                conn.execute(db.text(
                    "ALTER TABLE task_file ADD display_name VARCHAR2(255)"
                    if db.engine.dialect.name == 'oracle'
                    else "ALTER TABLE task_file ADD COLUMN display_name VARCHAR(255)"
                ))
                conn.commit()

        # Add manager_id column to user if missing
        user_cols = [c['name'] for c in inspector.get_columns('user')]
        if 'manager_id' not in user_cols:
            with db.engine.connect() as conn:
                conn.execute(db.text(
                    "ALTER TABLE user ADD manager_id NUMBER"
                    if db.engine.dialect.name == 'oracle'
                    else "ALTER TABLE user ADD COLUMN manager_id INTEGER"
                ))
                conn.commit()

        # Add is_deleted column to task if missing
        task_cols = [c['name'] for c in inspector.get_columns('task')]
        if 'is_deleted' not in task_cols:
            with db.engine.connect() as conn:
                conn.execute(db.text(
                    "ALTER TABLE task ADD is_deleted NUMBER DEFAULT 0"
                    if db.engine.dialect.name == 'oracle'
                    else "ALTER TABLE task ADD COLUMN is_deleted INTEGER DEFAULT 0"
                ))
                conn.commit()

        # Add telegram_chat_id column to user if missing
        if 'telegram_chat_id' not in user_cols:
            with db.engine.connect() as conn:
                conn.execute(db.text(
                    "ALTER TABLE user ADD telegram_chat_id VARCHAR2(100)"
                    if db.engine.dialect.name == 'oracle'
                    else "ALTER TABLE user ADD COLUMN telegram_chat_id VARCHAR(100)"
                ))
                conn.commit()

        # Add google_refresh_token column to user if missing
        if 'google_refresh_token' not in user_cols:
            with db.engine.connect() as conn:
                conn.execute(db.text(
                    "ALTER TABLE user ADD google_refresh_token CLOB"
                    if db.engine.dialect.name == 'oracle'
                    else "ALTER TABLE user ADD COLUMN google_refresh_token TEXT"
                ))
                conn.commit()

        # Add google_access_token column to user if missing
        if 'google_access_token' not in user_cols:
            with db.engine.connect() as conn:
                conn.execute(db.text(
                    "ALTER TABLE user ADD google_access_token CLOB"
                    if db.engine.dialect.name == 'oracle'
                    else "ALTER TABLE user ADD COLUMN google_access_token TEXT"
                ))
                conn.commit()

        # Add google_token_expiry column to user if missing
        if 'google_token_expiry' not in user_cols:
            with db.engine.connect() as conn:
                conn.execute(db.text(
                    "ALTER TABLE user ADD google_token_expiry DATE"
                    if db.engine.dialect.name == 'oracle'
                    else "ALTER TABLE user ADD COLUMN google_token_expiry DATETIME"
                ))
                conn.commit()

        # Add uuid column to task if missing
        if 'uuid' not in task_cols:
            with db.engine.connect() as conn:
                conn.execute(db.text(
                    "ALTER TABLE task ADD uuid VARCHAR2(36)"
                    if db.engine.dialect.name == 'oracle'
                    else "ALTER TABLE task ADD COLUMN uuid VARCHAR(36)"
                ))
                conn.commit()

        # Add created_at column to task if missing
        if 'created_at' not in task_cols:
            with db.engine.connect() as conn:
                conn.execute(db.text(
                    "ALTER TABLE task ADD created_at DATE"
                    if db.engine.dialect.name == 'oracle'
                    else "ALTER TABLE task ADD COLUMN created_at DATETIME"
                ))
                conn.commit()

        # Add created_by_id column to task if missing
        if 'created_by_id' not in task_cols:
            with db.engine.connect() as conn:
                conn.execute(db.text(
                    "ALTER TABLE task ADD created_by_id NUMBER"
                    if db.engine.dialect.name == 'oracle'
                    else "ALTER TABLE task ADD COLUMN created_by_id INTEGER"
                ))
                conn.commit()

        # Add modified_at column to task if missing
        if 'modified_at' not in task_cols:
            with db.engine.connect() as conn:
                conn.execute(db.text(
                    "ALTER TABLE task ADD modified_at DATE"
                    if db.engine.dialect.name == 'oracle'
                    else "ALTER TABLE task ADD COLUMN modified_at DATETIME"
                ))
                conn.commit()

        # Add modified_by_id column to task if missing
        if 'modified_by_id' not in task_cols:
            with db.engine.connect() as conn:
                conn.execute(db.text(
                    "ALTER TABLE task ADD modified_by_id NUMBER"
                    if db.engine.dialect.name == 'oracle'
                    else "ALTER TABLE task ADD COLUMN modified_by_id INTEGER"
                ))
                conn.commit()

        # Add org-structure columns (department_id / room_id)
        def add_col_if_missing(table, col, oracle_type, other_type):
            cols = [c['name'] for c in inspector.get_columns(table)]
            if col not in cols:
                with db.engine.connect() as conn:
                    conn.execute(db.text(
                        f"ALTER TABLE {table} ADD {col} {oracle_type}"
                        if db.engine.dialect.name == 'oracle'
                        else f"ALTER TABLE {table} ADD COLUMN {col} {other_type}"
                    ))
                    conn.commit()

        add_col_if_missing('user', 'department_id', 'NUMBER', 'INTEGER')
        add_col_if_missing('user', 'room_id', 'NUMBER', 'INTEGER')
        add_col_if_missing('task', 'department_id', 'NUMBER', 'INTEGER')

        # Backfill existing tasks with UUIDs and creation records
        from backend.models import Task, User
        import uuid
        from datetime import datetime
        existing_tasks = Task.query.all()
        any_modified = False
        default_user = User.query.first()
        
        for t in existing_tasks:
            if not t.uuid:
                t.uuid = str(uuid.uuid4())
                any_modified = True
            if not t.created_at:
                t.created_at = t.start_date or datetime.utcnow()
                any_modified = True
            if not t.created_by_id:
                t.created_by_id = t.assigner_id or t.assignee_id or (default_user.id if default_user else None)
                any_modified = True
                
        if any_modified:
            db.session.commit()


if __name__ == '__main__':
    run_migrations()
    os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
    
    # Start Telegram background polling bot
    if os.environ.get("WERKZEUG_RUN_MAIN") == "true" or not app.config.get('DEBUG', False):
        from utils.telegram_utils import TelegramBotPollThread
        poll_thread = TelegramBotPollThread(app)
        poll_thread.start()

    app.run(debug=True)