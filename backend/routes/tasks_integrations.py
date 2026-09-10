import os
import json
import time
import urllib.request
import urllib.parse
from datetime import datetime
from flask import Blueprint, request, jsonify, redirect, url_for, current_app
from flask_login import login_required, current_user
from backend.models import db, User, Task
from backend.routes._shared import get_task_tree

tasks_integrations_bp = Blueprint('tasks_integrations', __name__)

@tasks_integrations_bp.route('/api/calendar/export', methods=['GET'])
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


@tasks_integrations_bp.route('/api/auth/google', methods=['GET'])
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


@tasks_integrations_bp.route('/api/auth/google/callback', methods=['GET'])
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


@tasks_integrations_bp.route('/api/calendar/sync', methods=['POST'])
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


@tasks_integrations_bp.route("/api/auth/google/disconnect", methods=["POST"])
@login_required
def disconnect_google():
    current_user.google_refresh_token = None
    current_user.google_access_token = None
    current_user.google_token_expiry = None
    db.session.commit()
    return jsonify({"status": "success"})



