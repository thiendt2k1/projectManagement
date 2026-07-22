# Project Management — Hospital 115 IT Department

A full-stack task/project management system for tracking work assignments, deadlines, progress, and team collaboration.

---

## 📱 System Information & Features

This task-based project management system is designed to visualize projects onto an interactive Gantt chart, manage priorities, and support concurrent multi-user collaboration. The interface is optimized to be responsive and friendly for both desktop web browsers and mobile application users.

### Core Features:
- **Concurrency**: Full support for multiple concurrent users working on task boards.
- **Mobile Friendly**: Fully responsive design with touch-first accessibility.
- **Light & Dark Theme Switch**: Instantly toggles between high-contrast light theme and glassmorphism dark theme (stored in `localStorage` for persistence, defaulting to browser/system preference on startup).
- **Task Chat & Discussions**:
  - *Unified Task Chat*: Threaded messaging bubbles within each task drawer.
  - *Notification alerts*: Tagging team members using `@username` or `@everyone` triggers browser-level toast alerts (displayed for 20 seconds) and logs timestamps in the `Notification` table.
- **File Upload & Management**:
  - Drag-and-drop file drops and clipboard image paste uploads.
  - Suffix duplicate uploads automatically: `[base_name]_[username]_[timestamp].[ext]`.
  - Co-assignee permission blocks: Co-assignees cannot delete files uploaded by other users.
- **Authentication & Security**:
  - *Stateful & Stateless Sessions*: Support for standard Flask session cookies and standalone JWT (JSON Web Tokens).
  - *JWT Expiration & Refresh*: Tokens expire in 72 hours and auto-slide/refresh on every status check request. Expired tokens trigger automatic redirection to the `/login` page.
  - *RBS (Role-Based Security)*: Fine-grained access control for roles: **Admin**, **Manager**, and **Staff**.
  - *Rate Limiting*: Rate limit protection (max 5 requests per 10 minutes) on authentication routes (`/login`, `/register`, `/reset_request`) to prevent brute-force attacks.
- **Task Hierarchy**: Assignment of subtasks to lower levels, with parent/child dependency constraints.
- **Admin Central Command**: Create administrative labels and execute soft-delete/restore operations.
- **Admin User Management Panel**: Accessible to Admins to assign subordinates to managers via checkbox selection, reset passwords (with auto-generation support), and delete users (tasks returned to manager).
- **Kanban Board View**: Unified visual status layout with Pending, Working, Done, and Incomplete columns.
- **Calendar Board View**: Timeline and monthly task grid showing active items with range switching (prev/current month, current week).
- **Google Calendar Sync**: Native user consent OAuth integration to automatically sync task schedules.
- **Telegram Bot Worker**: Active command handler for user login, listing pending tasks, adding task structures, and instant change notifications.
- **Right-sliding form drawers**: Task creation, editing, and details forms slide out from the right on both desktop and mobile, solving modal input clipping and nested scrollbar issues.
- **Task Auditing & UUIDs**: Unique version 4 UUIDs are generated for each task. Creation and modification metrics (author account and timestamp logs) are captured on the database level and displayed in the details panel.

---

## 🛠️ Tech Stack

| Layer | Technology | Details |
|---|---|---|
| **Frontend** | Angular 22 | Standalone components, signals, reactive forms |
| **Gantt Library** | Frappe Gantt | SVG interactive timeline visualization |
| **Backend** | Flask (Python) | REST API with blueprints, custom JWT/Session authorization |
| **ORM** | SQLAlchemy | Dialect-agnostic — works with SQLite and Oracle |
| **Database (Dev)** | SQLite | Zero-setup, file-based, offline-friendly |
| **Database (Prod)** | Oracle DB | Hospital infrastructure standard |
| **Security** | Custom JWT + Rate Limiter + CSRF | Cryptographic token protection and rate limiting |

---

## 📁 Consolidated Project Structure

The project code is modularized and consolidated into distinct directories:

```
ProjectManagement/
├── backend/                # Flask application code
│   ├── routes/             # Blueprints (auth.py, tasks.py)
│   ├── templates/          # Backend HTML UI templates (disabled by default)
│   ├── app.py              # Flask entry point & request loaders
│   ├── config.py           # Configuration (DB URL, uploads)
│   └── models.py           # SQLAlchemy models (User, Task, ChatMessage)
├── frontend/               # Angular client application
│   ├── src/app/
│   │   ├── pages/          # Login, Register, Dashboard, Gantt pages
│   │   ├── services/       # Auth and Task services, interceptors, guards
│   │   └── app.routes.ts   # Route definitions
│   └── package.json        # Node dependencies & serve configuration
├── utils/                  # Standalone Helper Utilities
│   ├── jwt_utils.py        # Cryptographic JWT signing & decoding
│   ├── rate_limiter.py     # Endpoint rate limiter decorator
│   └── mail_utils.py       # Email notification utilities (SMTP & OAuth2)
├── uploads/                # Task attachments
├── instance/               # SQLite database directory
├── .env                    # Environment variables (DB URL, secrets, roles)
├── requirements.txt        # Python backend dependencies
└── run_app.py              # Cross-process supervisor & error monitor
```

---

## 🚀 Quick Start

### Prerequisites
- Python 3.10+
- Node.js 20+
- npm 10+

### Run via Orchestrator Script (Recommended)
We provide a unified orchestrator script that launches both the Flask backend and the Angular dev server concurrently, handles process synchronization, and scans logs to print critical alerts if errors/warnings occur:

```bash
# Run the application
python run_app.py
```
- **Backend API URL**: `http://localhost:5000`
- **Frontend App URL**: `http://localhost:4200`
- To stop both servers safely, press `Ctrl+C` in the terminal.

---

## 📡 API Endpoints

### Authentication (Rate Limited: Max 5 POST req/10 min)
| Method | Endpoint | Description |
|---|---|---|
| POST | `/register` | Register a new user |
| POST | `/login` | Authenticate user & return Session cookie + JWT |
| GET | `/logout` | Terminate session & clear local storage |
| GET | `/api/auth/status` | Verify user status & refresh JWT 72h window |
| GET | `/api/users` | Return all users (returns manager and subordinate links) |

### Administrative Controls (Admin Only)
| Method | Endpoint | Description |
|---|---|---|
| GET | `/api/admin/users` | List all users with manager profiles |
| POST | `/api/admin/users/<id>/reset_password` | Reset password (supports auto-generate if password blank) |
| POST | `/api/admin/users/<id>/delete` | Delete user, reassigning tasks to manager |
| POST | `/api/admin/users/<mgr_id>/assign_subordinates` | Assign subordinates list to manager |

### Tasks & Notifications
| Method | Endpoint | Description |
|---|---|---|
| GET | `/api/tasks/list` | List tasks (filtered by active/upcoming/done/deleted) |
| POST | `/api/tasks/create` | Create a new task assignment (supports co-assignees) |
| POST | `/api/tasks/<id>/edit` | Modify task details, parent hierarchy, and co-assignees |
| POST | `/api/tasks/<id>/delete` | Soft-delete a task |
| GET/POST | `/api/tasks/<id>/comments` | Get/Add task messages (scans `@` tags) |
| POST | `/api/tasks/<id>/delete_file/<file_id>` | Delete file attachment (checks uploader ownership) |
| GET | `/api/notifications` | Get notifications for current user |
| POST | `/api/notifications/<id>/read` | Mark notification as read |
| GET | `/api/gantt` | Gantt chart timeline series |
| GET | `/api/calendar/export` | Export active tasks to standard `.ics` calendar format |
| GET | `/api/auth/google` | Trigger OAuth redirection to Google Calendar consent |
| GET | `/api/auth/google/callback` | OAuth callback to exchange authorization tokens |
| POST | `/api/calendar/sync` | Sync active task events directly to user's Google Calendar |

---

## 🤖 Telegram Bot Setup & User Guide

### 1. Create a Telegram Bot
1. Open the Telegram app and search for the official account **`@BotFather`**.
2. Start a chat and send the command:
   ```telegram
   /newbot
   ```
3. Follow the prompts:
   - Provide a display name for your bot (e.g., `115 Project Manager`).
   - Choose a unique username ending in `bot` (e.g., `hosp115_task_bot`).
4. Copy the generated **HTTP API Access Token** (looks like `123456789:ABCdefGhIJKlmNoPQRsTUVwxyZ`).

### 2. Configuration & Start
1. Add the token and host URL to your backend configuration (usually in your `.env` file):
   ```env
   TELEGRAM_BOT_TOKEN=123456789:ABCdefGhIJKlmNoPQRsTUVwxyZ
   SERVER_HOST_URL=http://localhost:5000
   ```
2. The bot worker thread polls Telegram's `getUpdates` API in the background. It starts automatically when you run the Flask application:
   ```bash
   python run_app.py
   ```

### 3. User Quick Start
For new users to connect to the bot:
1. Search for your bot username on Telegram (e.g., `@hosp115_task_bot`) and click **Start** or send `/start`.
2. Authenticate and link your chat by running:
   ```telegram
   /login <username> <password>
   ```
   *Note: For safety, the bot automatically deletes your credential message from the chat history.*
3. Retrieve your active tasks and attachment download links:
   ```telegram
   /tasks
   ```
4. Download files directly as Telegram documents:
   ```telegram
   /files <task_id>
   ```
5. Unlink your account anytime:
   ```telegram
   /logout
   ```

---

## 📝 Changelog

### v3.5.0 - [2026-07-22]
### Added
- **Default Theme Browser Sync**: Configured Login, Register, Dashboard, and Gantt pages to detect and match the browser/system theme preference automatically if no storage token is set.
- **Unified Task Exclusions**: Consolidated all gitignore patterns into the root `.gitignore` file (uncommenting IDE settings, adding OS-specific exclusions, ignoring node dependencies/build outputs) and whitelisted `requirements.txt`.
- **Dynamic Task Filters**: Aligned active, completed, and deleted task filtering consistently across List, Kanban, and Calendar views.

### Removed
- **Upcoming Tasks View**: Removed the redundant "Upcoming Tasks" navigation tab and metric card from the dashboard system.

### Fixed
- **Google Calendar Dropdown Layering**: Resolved a Z-index overlapping issue by setting an isolated stacking context for the `.view-controls-bar` class, ensuring the dropdown stays on top of task cards.

### v3.4.0 - [2026-07-22]
### Added
- **Simplified Calendar Dropdown UI**: Combined Google Calendar buttons into a single clean dropdown displaying connection status and actions (Sync Events, Export ICS, Disconnect).
- **Mock OAuth Developer Flow**: Redirects to a local mock callback if Google client credentials are not configured, assigning simulated tokens to allow sync flow testing.
- **Telegram Bot Setup Guide**: Added detailed instructions for creating and starting the bot with `@BotFather`.
- **Extended Bot Notifications**: Formatted Telegram alert alerts to list assigners, assignees, co-assignees, start/end dates, and notes.
- **Bot Document Retrieval**: Supported sending files directly as Telegram documents via `/files <task_id>` and list maps inside `/tasks`.

### v3.3.0 - [2026-07-22]
### Added
- **Right-sliding form drawers**: Replaced all task creation and editing popup modals with right-sliding side drawers to eliminate date element clipping and improve vertical scroll UX.
- **Task UUIDs**: Automatically generate and store unique UUIDv4 string identifiers for each task on database creation.
- **Auditing Logs**: Log task creators, creation timestamps, modifiers, and modification timestamps in the database, rendering logs directly in the Task Details panel.
- **Task Creation Attachments UI**: Integrated multiple document staging selectors directly in the task creation form.

### v3.2.0 - [2026-07-22]
### Added
- **Kanban Board**: Drag-and-drop or categorized task boards showing Pending, Working, Done, and Incomplete tasks in status columns.
- **Calendar Board**: Interactive monthly and 7-day weekly task calendar view with date range switcher and highlighted current day indicator.
- **Google Calendar OAuth Sync**: Direct User Consent flow to link Google Calendar accounts and sync active tasks dynamically. Exposes `.ics` feeds for subscription.
- **Telegram Bot**: Polling bot thread responding to `/login`, `/tasks`, and `/addtask` commands with strict role checking (Staff restricted to self-assignment and cannot assign to Admins/Managers).
- **Changelog**: Formally detailed recent features and updates.

### v3.1.0 - [2026-07-10]
### Added
- **Light Theme Switcher**: Added styles.css CSS variable overrides for body.light-theme, providing a premium high-contrast light theme. Toggle switches persist in localStorage.
- **Date defaults**: Task Start Date defaults to `now` (with -1 week select permission) and End Date defaults to `now + 4 hours`.
- **Task Co-Assignment**: Many-to-many relationship using `task_co_assignee` association table. Co-assigned staff receive equal edit/toggle permissions.
- **File Upload Protection**: If a filename duplicates an existing task file, a suffix is appended: `[filename]_[username]_[timestamp].[ext]`. Users cannot delete files uploaded by others.
- **Drag & Drop and Paste Support**: Upload attachments via drag-and-drop dropzones or pasting screenshot clipboard images.
- **@ Mentions & Toast Alerts**: Chat mentions (`@username` or `@everyone`) register notifications in the DB. Active users receive 20-second browser toast notifications.
- **Admin User Management**: Checkbox search list for manager subordinate mapping, password resets (including auto-generation display), and user deletes (returning tasks to manager).
- **Frappe Gantt Library Integration**: Replaced legacy CSS timeline with the native interactive `frappe-gantt` SVG timeline component.

### Fixed
- **CSRF Bootstrapping Block**: Excluded login, registration, and password reset endpoints from Flask global CSRF validation to allow the Angular client to bootstrap session state.
- **Broken Object Access (IDOR) on Toggle**: Added role/assignee checks on the `/toggle_done/<id>` endpoint.
- **Stored XSS in Uploads**: Forced attachments to download using `as_attachment=True` inside `send_from_directory`.
- **Staff Assignment Validation**: Implemented checks in creation/editing APIs to prevent Staff from assigning tasks to managers or admins.

## TO DO IN FUTURE
A good task management app should help people capture work quickly, stay organized, and make progress without adding unnecessary complexity. The best feature set depends on the audience (personal use, teams, students, developers, etc.), but a strong foundation looks like this:

### Core task management
Create, edit, and delete tasks
Task title and detailed description
Due dates and reminders
Priority levels (Low, Medium, High)
Status (To Do, In Progress, Done)
Categories or tags
Recurring tasks
Subtasks and checklists

### Organization
Projects or folders
Lists or boards
Custom labels
Search
Filters (due today, overdue, priority, tag)
Sorting (date, priority, alphabetical)
### Productivity features
Calendar view
Kanban board
Timeline or Gantt view (for larger projects)
Daily agenda
### Progress tracking
Time estimates
Time tracking
Pomodoro timer (optional)
### Notifications
Due date reminders
Push notifications
Email notifications (optional)
Snooze reminders
Smart reminders based on location or time (optional)
### Collaboration
Share projects
Assign tasks
Comments
Mentions (@username)
File attachments
Activity history
Permissions and roles
### User experience
Quick add task
Drag-and-drop organization
Keyboard shortcuts
Dark mode
Offline support
Mobile and desktop sync
Autosave
### Customization
Custom task fields
Custom workflows
Custom themes
Personalized dashboard
Saved filters
### Analytics
Completed tasks
Productivity trends
Weekly/monthly reports
Streak tracking
Time spent per project
### Integrations
Calendar (Google, Outlook, Apple)
Email
Slack or Microsoft Teams
Cloud storage
GitHub/Jira (for developers)
Automation tools

### Security
User authentication
Two-factor authentication
Data encryption
Backup and restore
Export/import data

### AI features (modern apps)
Natural language task creation
"Meeting with Sarah tomorrow at 2 PM"
Smart due date suggestions
Task prioritization
Daily planning suggestions
Break large tasks into subtasks
Summarize project progress
Detect overdue risks