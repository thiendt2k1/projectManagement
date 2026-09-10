from flask_sqlalchemy import SQLAlchemy
from flask_login import UserMixin
from datetime import datetime
import uuid

db = SQLAlchemy()

# Many-to-many relationship table for co-assignees
task_co_assignee = db.Table('task_co_assignee',
    db.Column('task_id', db.Integer, db.ForeignKey('task.id'), primary_key=True),
    db.Column('user_id', db.Integer, db.ForeignKey('user.id'), primary_key=True)
)

class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(150), unique=True, nullable=False)
    email = db.Column(db.String(150), unique=True, nullable=False)
    password_hash = db.Column(db.String(256), nullable=False)
    role = db.Column(db.String(50), default='Staff')
    
    # Manager-Subordinate relationship
    manager_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=True)
    manager = db.relationship('User', remote_side=[id], backref=db.backref('subordinates', lazy='dynamic'))

    # Telegram integration
    telegram_chat_id = db.Column(db.String(100), nullable=True, unique=True)

    # Google Calendar OAuth integration
    google_refresh_token = db.Column(db.Text, nullable=True)
    google_access_token = db.Column(db.Text, nullable=True)
    google_token_expiry = db.Column(db.DateTime, nullable=True)

    # Org structure
    department_id = db.Column(db.Integer, db.ForeignKey('department.id'), nullable=True)
    room_id = db.Column(db.Integer, db.ForeignKey('room.id'), nullable=True)


class Department(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), unique=True, nullable=False)
    head_user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=True)
    head = db.relationship('User', foreign_keys=[head_user_id], backref=db.backref('headed_departments'))
    rooms = db.relationship('Room', backref='department', cascade='all, delete-orphan')
    users = db.relationship('User', foreign_keys='User.department_id', backref='dept_membership')


class Room(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    department_id = db.Column(db.Integer, db.ForeignKey('department.id'), nullable=False)
    lead_user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=True)
    lead = db.relationship('User', foreign_keys=[lead_user_id], backref=db.backref('led_rooms'))
    users = db.relationship('User', foreign_keys='User.room_id', backref='room_membership')

task_label = db.Table('task_label',
    db.Column('task_id', db.Integer, db.ForeignKey('task.id'), primary_key=True),
    db.Column('label_id', db.Integer, db.ForeignKey('label.id'), primary_key=True)
)

class Task(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    uuid = db.Column(db.String(36), unique=True, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    created_by_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=True)
    modified_at = db.Column(db.DateTime, nullable=True, onupdate=datetime.utcnow)
    modified_by_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=True)

    name = db.Column(db.String(150), nullable=False)
    start_date = db.Column(db.DateTime, nullable=False)
    end_date = db.Column(db.DateTime, nullable=False)
    original_end_date = db.Column(db.DateTime, nullable=False) 
    status = db.Column(db.String(50), default="Pending")
    progress = db.Column(db.Integer, default=0)
    notes = db.Column(db.Text, nullable=True)
    is_deleted = db.Column(db.Integer, default=0) # 0 = Active, 1 = Soft Deleted
    
    # Assignment & Files
    assignment_status = db.Column(db.String(50), default="Accepted") # Pending, Accepted, Rejected
    file_path = db.Column(db.String(255), nullable=True) # Kept for compatibility

    department_id = db.Column(db.Integer, db.ForeignKey('department.id'), nullable=True)
    department = db.relationship('Department', backref='tasks')
    
    assignee_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    assigner_id = db.Column(db.Integer, db.ForeignKey('user.id')) # Who assigned it
    
    parent_id = db.Column(db.Integer, db.ForeignKey('task.id'), nullable=True)
    subtasks = db.relationship('Task', backref=db.backref('parent', remote_side=[id]), cascade="all, delete-orphan")
    labels = db.relationship('Label', secondary=task_label, backref=db.backref('tasks', lazy='dynamic'))
    updates = db.relationship('TaskUpdate', backref='task', lazy=True)
    
    assignee = db.relationship("User", foreign_keys="Task.assignee_id", backref="assigned_tasks")
    assigner = db.relationship("User", foreign_keys="Task.assigner_id")
    created_by = db.relationship("User", foreign_keys="Task.created_by_id")
    modified_by = db.relationship("User", foreign_keys="Task.modified_by_id")
    
    # Co-assignees relationship
    co_assignees = db.relationship('User', secondary=task_co_assignee, backref=db.backref('co_assigned_tasks', lazy='dynamic'))
    
    files = db.relationship('TaskFile', backref='task', cascade="all, delete-orphan")
    comments = db.relationship('Comment', backref='task', cascade="all, delete-orphan")


db.Index('ix_task_status', Task.status)
db.Index('ix_task_assignee', Task.assignee_id)
db.Index('ix_task_end_date', Task.end_date)
db.Index('ix_task_is_deleted', Task.is_deleted)

class TaskFile(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    task_id = db.Column(db.Integer, db.ForeignKey('task.id'), nullable=False)
    filename = db.Column(db.String(255), nullable=False)
    display_name = db.Column(db.String(255), nullable=True)
    file_hash = db.Column(db.String(64), nullable=True)
    uploader_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=True) # To identify uploader
    uploader = db.relationship('User')

class Comment(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    task_id = db.Column(db.Integer, db.ForeignKey('task.id'), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    content = db.Column(db.Text, nullable=False)
    timestamp = db.Column(db.DateTime, default=datetime.now)
    
    user = db.relationship('User')

class Label(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(50), nullable=False)
    is_admin_label = db.Column(db.Boolean, default=False) 
    creator_id = db.Column(db.Integer, db.ForeignKey('user.id'))

class TaskUpdate(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    task_id = db.Column(db.Integer, db.ForeignKey('task.id'))
    date_logged = db.Column(db.DateTime, default=datetime.now)
    progress_percent = db.Column(db.Integer)
    notes = db.Column(db.Text)

class NotificationTrigger(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    task_id = db.Column(db.Integer, db.ForeignKey('task.id'))
    trigger_type = db.Column(db.String(50)) # 'days_before', 'hours_before', 'exact_date'
    trigger_value = db.Column(db.String(100)) # e.g., "1", "24", or "2026-07-05 10:00"

class ChatMessage(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    content = db.Column(db.Text, nullable=False)
    timestamp = db.Column(db.DateTime, default=datetime.now)
    
    user = db.relationship('User', backref=db.backref('chat_messages', lazy=True))

class Notification(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    sender_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    task_id = db.Column(db.Integer, db.ForeignKey('task.id'), nullable=False)
    message = db.Column(db.String(255), nullable=False)
    timestamp = db.Column(db.DateTime, default=datetime.now)
    read_at = db.Column(db.DateTime, nullable=True) # None = Unread
    
    user = db.relationship('User', foreign_keys=[user_id], backref=db.backref('notifications', lazy='dynamic'))
    sender = db.relationship('User', foreign_keys=[sender_id])
    task = db.relationship('Task')
