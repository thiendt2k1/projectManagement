import os
import json
import urllib.request
import urllib.parse
import threading
import time
from datetime import datetime
from flask import current_app
from backend.models import db, User, Task

TELEGRAM_BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN")

def send_telegram_notification(chat_id, message):
    """Send message to a specific Telegram chat_id."""
    if not TELEGRAM_BOT_TOKEN or not chat_id:
        print(f"[Telegram Notification Fallback] chat_id={chat_id}, message: {message}")
        return False
        
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    params = {
        "chat_id": chat_id,
        "text": message,
        "parse_mode": "HTML"
    }
    data = urllib.parse.urlencode(params).encode("utf-8")
    req = urllib.request.Request(url, data=data)
    try:
        with urllib.request.urlopen(req, timeout=10) as response:
            return True
    except Exception as e:
        print("[Telegram Utility] Failed to send message:", e)
        return False

def send_telegram_document(chat_id, file_path, display_name):
    """Send a local file as a document via Telegram Bot API."""
    if not TELEGRAM_BOT_TOKEN or not chat_id or not os.path.exists(file_path):
        return False
        
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendDocument"
    try:
        with open(file_path, "rb") as f:
            file_data = f.read()
    except Exception as e:
        print(f"Error reading file {file_path}: {e}")
        return False

    boundary = "----TelegramBotBoundary"
    part1 = f"--{boundary}\r\nContent-Disposition: form-data; name=\"chat_id\"\r\n\r\n{chat_id}\r\n".encode("utf-8")
    part2 = (
        f"--{boundary}\r\n"
        f"Content-Disposition: form-data; name=\"document\"; filename=\"{display_name}\"\r\n"
        f"Content-Type: application/octet-stream\r\n\r\n"
    ).encode("utf-8")
    part3 = f"\r\n--{boundary}--\r\n".encode("utf-8")
    
    body = part1 + part2 + file_data + part3
    req = urllib.request.Request(url, data=body)
    req.add_header("Content-Type", f"multipart/form-data; boundary={boundary}")
    try:
        with urllib.request.urlopen(req, timeout=20) as response:
            return True
    except Exception as e:
        print("[Telegram Utility] Failed to send document:", e)
        return False

def broadcast_task_notification(task, action_type="create", sender_name="System"):
    """Broadcast notifications to assignees/co-assignees over Telegram if they are linked."""
    message = ""
    if action_type == "create":
        co_list = ", ".join([f"@{co.username}" for co in task.co_assignees]) if task.co_assignees else "None"
        message = (
            f"🔔 <b>New Task Assigned</b>\n\n"
            f"📌 <b>Task Name:</b> {task.name}\n"
            f"👤 <b>Assigned By:</b> @{sender_name}\n"
            f"👥 <b>Primary Assignee:</b> @{task.assignee.username if task.assignee else 'Unassigned'}\n"
            f"🔗 <b>Co-Assignees:</b> {co_list}\n"
            f"📅 <b>Start Date:</b> {task.start_date.strftime('%d/%m/%Y %H:%M')}\n"
            f"⌛ <b>Deadline:</b> {task.end_date.strftime('%d/%m/%Y %H:%M')}\n"
            f"📝 <b>Notes:</b> {task.notes or 'None'}"
        )
    elif action_type == "status_update":
        message = (
            f"🔄 <b>Task Status Update</b>\n\n"
            f"📌 <b>Task:</b> {task.name}\n"
            f"📈 <b>Progress:</b> {task.progress}%\n"
            f"🚦 <b>Status:</b> {task.status}"
        )

    # 1. Primary Assignee
    if task.assignee and task.assignee.telegram_chat_id:
        send_telegram_notification(task.assignee.telegram_chat_id, message)

    # 2. Co-assignees
    if task.co_assignees:
        for co in task.co_assignees:
            if co.telegram_chat_id:
                send_telegram_notification(co.telegram_chat_id, message)

class TelegramBotPollThread(threading.Thread):
    def __init__(self, app):
        super().__init__()
        self.app = app
        self.daemon = True
        self.offset = 0

    def run(self):
        if not TELEGRAM_BOT_TOKEN:
            print("[Telegram Bot] TELEGRAM_BOT_TOKEN not found in environment. Polling disabled.")
            return

        print("[Telegram Bot] Starting polling worker...")
        while True:
            try:
                self.poll_updates()
            except Exception as e:
                print("[Telegram Bot] Polling loop error:", e)
            time.sleep(3)

    def poll_updates(self):
        url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/getUpdates"
        params = {"timeout": 10}
        if self.offset:
            params["offset"] = self.offset

        query_string = urllib.parse.urlencode(params)
        req = urllib.request.Request(f"{url}?{query_string}")
        
        try:
            with urllib.request.urlopen(req, timeout=15) as response:
                res_data = json.loads(response.read().decode("utf-8"))
                if not res_data.get("ok"):
                    return
                    
                for update in res_data.get("result", []):
                    self.offset = update["update_id"] + 1
                    if "message" in update:
                        self.handle_message(update["message"])
        except Exception as e:
            # Handle timeout/network issues gracefully without flooding logs
            pass

    def handle_message(self, message_data):
        chat_id = message_data["chat"]["id"]
        text = message_data.get("text", "").strip()
        
        if not text:
            return

        parts = text.split(maxsplit=4)
        command = parts[0].lower()

        if command == "/start" or command == "/help":
            help_text = (
                "👋 <b>Welcome to Project Management Bot!</b>\n\n"
                "Available commands:\n"
                "🔑 <code>/login &lt;username&gt; &lt;password&gt;</code> - Link your account\n"
                "📌 <code>/addtask &lt;name&gt; | &lt;assignee_username&gt; | &lt;deadline_dd-mm-yyyy HH:MM&gt; | &lt;notes&gt;</code> - Create task\n"
                "📋 <code>/tasks</code> - List your pending tasks\n"
                "📁 <code>/files &lt;task_id&gt;</code> - Retrieve task files\n"
                "🚪 <code>/logout</code> - Unlink Telegram"
            )
            send_telegram_notification(chat_id, help_text)
            return

        with self.app.app_context():
            if command == "/login":
                if len(parts) < 3:
                    send_telegram_notification(chat_id, "⚠️ Usage: <code>/login &lt;username&gt; &lt;password&gt;</code>")
                    return
                username = parts[1]
                password = parts[2]
                
                # Verify user
                from werkzeug.security import check_password_hash
                user = User.query.filter_by(username=username).first()
                if user and check_password_hash(user.password_hash, password):
                    # Link account (clearing previous link if exists)
                    existing = User.query.filter_by(telegram_chat_id=str(chat_id)).first()
                    if existing:
                        existing.telegram_chat_id = None
                    user.telegram_chat_id = str(chat_id)
                    db.session.commit()
                    send_telegram_notification(chat_id, f"✅ Account successfully linked to user: <b>{user.username}</b>!")
                else:
                    send_telegram_notification(chat_id, "❌ Invalid username or password.")
                return

            # Check if user is linked
            user = User.query.filter_by(telegram_chat_id=str(chat_id)).first()
            if not user:
                send_telegram_notification(chat_id, "🔒 Please login first using <code>/login &lt;username&gt; &lt;password&gt;</code>.")
                return

            if command == "/logout":
                user.telegram_chat_id = None
                db.session.commit()
                send_telegram_notification(chat_id, "🚪 Account unlinked successfully.")
                return

            elif command == "/tasks":
                tasks = Task.query.filter_by(assignee_id=user.id, is_deleted=0).filter(Task.status != "Done").all()
                if not tasks:
                    send_telegram_notification(chat_id, "🎉 You have no pending tasks!")
                    return
                res = ["📋 <b>Your Pending Tasks:</b>\n"]
                for t in tasks:
                    task_info = f"• [ID: {t.id}] <b>{t.name}</b> (Due: {t.end_date.strftime('%d/%m/%Y %H:%M')}) - {t.status} ({t.progress}%)"
                    if t.files:
                        host_url = os.environ.get("SERVER_HOST_URL", "http://localhost:5000")
                        files_str = ", ".join([f"<a href='{host_url}/uploads/{f.filename}'>{f.display_name or f.filename.split('_', 1)[-1]}</a>" for f in t.files])
                        task_info += f"\n  📎 <i>Files:</i> {files_str}"
                    res.append(task_info)
                send_telegram_notification(chat_id, "\n".join(res))

            elif command == "/addtask":
                # Expected text format: /addtask Name | Assignee | Deadline | Notes
                # Example: /addtask Code Review | staff1 | 25-07-2026 18:00 | Review auth logic
                full_args = text[len("/addtask"):].strip()
                if not full_args:
                    send_telegram_notification(chat_id, "⚠️ Usage: <code>/addtask Name | Assignee | Deadline (dd-mm-yyyy HH:MM) | Notes</code>")
                    return
                
                arg_parts = [p.strip() for p in full_args.split("|")]
                if len(arg_parts) < 3:
                    send_telegram_notification(chat_id, "⚠️ Please provide Name, Assignee, and Deadline separated by '|'.")
                    return
                
                name = arg_parts[0]
                target_username = arg_parts[1]
                deadline_str = arg_parts[2]
                notes = arg_parts[3] if len(arg_parts) > 3 else ""

                # Find assignee
                target_user = User.query.filter_by(username=target_username).first()
                if not target_user:
                    send_telegram_notification(chat_id, f"❌ User <b>{target_username}</b> not found.")
                    return

                # Role check validation matching 1B
                if user.role == "Staff":
                    if target_user.id != user.id:
                        send_telegram_notification(chat_id, "❌ Access Denied: Staff members can only assign tasks to themselves.")
                        return
                else:
                    # Admins/Managers cannot assign tasks to managers/admins if they are acting on staff constraints, 
                    # but since they are admins/managers they can assign to staff.
                    pass

                # Prevent Staff assigning tasks to Admins/Managers
                if target_user.role in ["Admin", "Manager"] and user.role == "Staff":
                    send_telegram_notification(chat_id, "❌ Access Denied: Staff members cannot assign tasks to Admins or Managers.")
                    return

                # Parse deadline
                try:
                    deadline = datetime.strptime(deadline_str, "%d-%m-%y %H:%M") if len(deadline_str.split("-")[2].split()[0]) == 2 else datetime.strptime(deadline_str, "%d-%m-%Y %H:%M")
                except ValueError:
                    send_telegram_notification(chat_id, "❌ Invalid date format. Use: <code>dd-mm-yyyy HH:MM</code>")
                    return

                # Create task
                start_date = datetime.now()
                assignment_status = "Accepted" if target_user.id == user.id else "Pending"
                
                task = Task(
                    name=name,
                    start_date=start_date,
                    end_date=deadline,
                    original_end_date=deadline,
                    status="Pending",
                    assignment_status=assignment_status,
                    assignee_id=target_user.id,
                    assigner_id=user.id,
                    notes=notes
                )
                db.session.add(task)
                db.session.commit()

                send_telegram_notification(chat_id, f"✅ Task <b>{task.name}</b> successfully created & assigned to <b>{target_user.username}</b>!")
                
                # Send notification to target user if linked and different
                if target_user.id != user.id:
                    broadcast_task_notification(task, "create", user.username)

            elif command == "/files":
                if len(parts) < 2:
                    send_telegram_notification(chat_id, "⚠️ Usage: <code>/files &lt;task_id&gt;</code>")
                    return
                try:
                    t_id = int(parts[1])
                except ValueError:
                    send_telegram_notification(chat_id, "❌ Invalid task ID.")
                    return
                
                task = Task.query.get(t_id)
                if not task or task.is_deleted == 1:
                    send_telegram_notification(chat_id, "❌ Task not found.")
                    return
                
                # Check permission: Admins/Managers can access, otherwise only assignees or co-assignees
                if user.role not in ["Admin", "Manager"] and task.assignee_id != user.id and user not in task.co_assignees:
                    send_telegram_notification(chat_id, "❌ Access Denied: You do not have permission to view files for this task.")
                    return
                
                if not task.files:
                    send_telegram_notification(chat_id, "📁 No attachments found for this task.")
                    return
                
                send_telegram_notification(chat_id, f"📁 Sending {len(task.files)} attachments for task: <b>{task.name}</b>...")
                for f in task.files:
                    file_path = os.path.join(current_app.config.get('UPLOAD_FOLDER', 'uploads'), f.filename)
                    if os.path.exists(file_path):
                        send_telegram_document(chat_id, file_path, f.display_name or f.filename.split('_', 1)[-1])
                    else:
                        host_url = os.environ.get("SERVER_HOST_URL", "http://localhost:5000")
                        send_telegram_notification(chat_id, f"⚠️ File missing on disk: <a href='{host_url}/uploads/{f.filename}'>{f.display_name or f.filename}</a>")
