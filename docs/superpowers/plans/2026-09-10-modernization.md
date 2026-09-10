# ProjectManagement Modernization Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Modernize the BV115 task-management app: legacy cleanup, backend split, department/room hierarchy + permissions, single light-theme responsive UI, enhanced Kanban, new table view, KPI dashboard, admin user management.

**Architecture:** Flask backend split into focused blueprints; new `Department`/`Room` models with a `backend/permissions.py` scoping helper; Angular 22 frontend decomposed from the dashboard mega-page into routed feature components sharing a signals-based task store; single light theme via CSS-variable tokens.

**Tech Stack:** Flask + SQLAlchemy (SQLite dev / Oracle prod), pytest, Angular 22 standalone + signals, Chart.js (via `ng add`/npm), no CSS framework.

**Spec:** `docs/superpowers/specs/2026-09-10-modernization-design.md`

## Global Constraints
- Python backend at `backend/`, tests in `backend/tests/` (pytest).
- Angular at `frontend/`; build check: `npm run build` in `frontend/`.
- Keep SQLite/Oracle dialect-agnostic (pattern: `db.engine.dialect.name` check, as in `app.py` migrations).
- Statuses are strings: `Pending`, `Working`, `Done`, `Incomplete` (do not introduce an enum).
- No dark theme; single light theme only.
- Every task list endpoint must be scoped through `permissions.py` helpers.
- Commit after each task with conventional-commit messages.

---

### Task 1: Legacy cleanup + gitignore

**Files:**
- Delete: `backend/templates/` (whole directory)
- Modify: `.gitignore`

- [ ] **Step 1:** `git rm -r backend/templates`
- [ ] **Step 2:** Append to `.gitignore`: `.venv/`, `__pycache__/`, `uploads/`, `instance/`, `*.db`
- [ ] **Step 3:** Verify app still starts: `python run_app.py` (backend boots; ignore frontend for now). Kill it after check.
- [ ] **Step 4:** Commit: `git commit -m "chore: remove legacy server-rendered UI, update gitignore"`

### Task 2: Backend route split (no behavior change)

**Files:**
- Modify: `backend/routes/tasks.py` → becomes thin re-export shim, content moved to:
- Create: `backend/routes/tasks_crud.py`, `backend/routes/tasks_files.py`, `backend/routes/tasks_comments.py`, `backend/routes/tasks_integrations.py`
- Modify: `backend/app.py` (register the four blueprints)

**Interfaces:**
- Produces: `tasks_crud_bp`, `tasks_files_bp`, `tasks_comments_bp`, `tasks_integrations_bp` (each `Blueprint(..., url_prefix="/api")`), imported in `app.py`.
- `tasks.py` keeps `tasks_bp = tasks_crud_bp` re-export for backward compatibility during transition.

- [ ] **Step 1:** Split by responsibility: CRUD endpoints (list/create/update/delete/assignee ops) → `tasks_crud.py`; upload/download/ICS file handling → `tasks_files.py`; comments/chat/notifications → `tasks_comments.py`; Google OAuth + Telegram hooks → `tasks_integrations.py`. Shared helpers (serialization, current-user fetch) go in a new `backend/routes/_shared.py`.
- [ ] **Step 2:** Remove duplicate endpoints: `/api/tasks/list`, `/create_task`, `/delete_task` (frontend will be updated in Task 5 to use canonical paths; check `frontend/src/app/services/task.service.ts` and update any calls in the same step).
- [ ] **Step 3:** Smoke test: `python run_app.py`, hit `GET /api/tasks` with a logged-in session → 200. `npm run build` in `frontend/`.
- [ ] **Step 4:** Commit: `feat: split tasks blueprint by responsibility, remove duplicate endpoints`

### Task 3: Department/Room models + migration

**Files:**
- Modify: `backend/models.py`
- Modify: `backend/app.py` (`run_migrations` column additions)

**Interfaces:**
- Produces: `Department(id, name, head_user_id)`, `Room(id, name, department_id, lead_user_id)`; `User.department_id`, `User.room_id`; `Task.department_id`; relationships `Department.head`, `Department.users`, `Department.rooms`, `Room.users`, `Task.department`.

- [ ] **Step 1: Add models to `backend/models.py`:**

```python
class Department(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), unique=True, nullable=False)
    head_user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=True)
    head = db.relationship('User', foreign_keys=[head_user_id], backref=db.backref('headed_departments'))
    rooms = db.relationship('Room', backref='department', cascade='all, delete-orphan')
    users = db.relationship('User', foreign_keys='User.department_id', backref='department')

class Room(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    department_id = db.Column(db.Integer, db.ForeignKey('department.id'), nullable=False)
    lead_user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=True)
    lead = db.relationship('User', foreign_keys=[lead_user_id], backref=db.backref('led_rooms'))
    users = db.relationship('User', foreign_keys='User.room_id', backref='room')
```

And on `User`:
```python
    department_id = db.Column(db.Integer, db.ForeignKey('department.id'), nullable=True)
    room_id = db.Column(db.Integer, db.ForeignKey('room.id'), nullable=True)
```
On `Task`:
```python
    department_id = db.Column(db.Integer, db.ForeignKey('department.id'), nullable=True)
    department = db.relationship('Department', backref='tasks')
```

- [ ] **Step 2:** In `run_migrations()` add dialect-safe column additions for `user.department_id`, `user.room_id`, `task.department_id` (copy the existing pattern at `app.py:92-146`). Tables `department`/`room` are created by `db.create_all()`.
- [ ] **Step 3:** Boot app, verify tables/columns created: `python -c "from backend.app import app; from backend.app import run_migrations; run_migrations()"` — wait, use: delete `instance/*.db` is NOT allowed (data). Instead boot once: `python run_app.py` and confirm no errors and new columns exist via inspector.
- [ ] **Step 4:** Commit: `feat: add Department and Room models with migrations`

### Task 4: Permissions module + tests

**Files:**
- Create: `backend/permissions.py`
- Create: `backend/tests/test_permissions.py`

**Interfaces:**
- Produces:
  - `ROLE_LEVELS = {'Admin': 3, 'Manager': 2, 'Staff': 1}` — dept head/room lead are overlay flags.
  - `user_role_level(user) -> int` (Admin=3; Manager=2; Staff=1; +1 effective if user heads their department or leads their room, capped at 3).
  - `can_manage_user(actor, target) -> bool` (Admin: any; dept head: users in own dept with lower level; room lead: users in own room; manager: own subordinates).
  - `visible_users(actor) -> query` (users the actor may see/manage).
  - `scoped_tasks(actor) -> query` (Admin: all; others: tasks where assignee/co_assignee/assigner/created_by == actor OR assignee in visible_users).
  - `require_role(*roles)` — decorator returning 403 JSON when insufficient.

- [ ] **Step 1: Write failing tests** (`backend/tests/test_permissions.py`, use a pytest fixture creating an in-memory SQLite app from `backend.app`):

```python
import pytest
from backend.app import app as flask_app
from backend.models import db, User, Department, Room

@pytest.fixture
def app():
    flask_app.config['TESTING'] = True
    flask_app.config['DATABASE_URL'] = 'sqlite://'
    with flask_app.app_context():
        db.create_all()
        yield flask_app
        db.session.remove()
        db.drop_all()

def make_user(name, role='Staff', dept=None, room=None):
    u = User(username=name, email=f'{name}@x.vn', password_hash='x', role=role)
    u.department_id = dept.id if dept else None
    u.room_id = room.id if room else None
    db.session.add(u); db.session.commit()
    return u

def test_department_head_can_manage_same_dept(app):
    d = Department(name='IT'); db.session.add(d); db.session.commit()
    head = make_user('head', dept=d); d.head_user_id = head.id; db.session.commit()
    staff = make_user('staff1', dept=d)
    other = make_user('other')
    from backend.permissions import can_manage_user
    assert can_manage_user(head, staff) is True
    assert can_manage_user(head, other) is False

def test_scoped_tasks_limits_staff_to_own(app):
    ...  # create two users + two tasks, assert scoped_tasks(staff) sees only own
```

- [ ] **Step 2:** Run: `pytest backend/tests/test_permissions.py -v` → FAIL (module missing).
- [ ] **Step 3: Implement `backend/permissions.py`** with the four functions above (pure SQLAlchemy queries; raise `PermissionError`/return 403 via `flask.jsonify` in the decorator).
- [ ] **Step 4:** Run tests → PASS. Commit: `feat: permission helpers with department/room scoping + tests`

### Task 5: Departments/Rooms/KPI/Admin API endpoints

**Files:**
- Create: `backend/routes/departments.py` (blueprint `dept_bp`, prefix `/api`)
- Create: `backend/routes/kpi.py` (blueprint `kpi_bp`, prefix `/api/kpi`)
- Modify: `backend/routes/auth.py` (admin user-management endpoints move/extend here, permission-scoped)
- Modify: `backend/app.py` (register both blueprints)
- Create: `backend/tests/test_api_departments.py`, `backend/tests/test_kpi.py`

**Interfaces:**
- Produces:
  - `GET/POST /api/departments`, `PUT/DELETE /api/departments/<id>` (Admin only)
  - `POST /api/departments/<id>/rooms`, `PUT/DELETE /api/rooms/<id>` (Admin or dept head)
  - `POST /api/departments/<id>/users`, `POST /api/rooms/<id>/users` (assign user)
  - `GET /api/departments` returns nested `{id, name, head: {id, username}, rooms: [...]}` tree
  - `GET /api/kpi/summary?from&to&department_id&user_id` → `{on_time_pct, overdue_count, avg_completion_days, total_done, total_created}`
  - `GET /api/kpi/throughput?from&to&department_id` → `{labels: [week/month buckets], created: [...], completed: [...]}`
  - `GET /api/kpi/status_distribution?department_id` → `{status: count}` map
  - `GET /api/kpi/departments?from&to` → per-department rollup rows
  - All use `flask_login.current_user` + `permissions` scoping; JSON error 403 otherwise.

- [ ] **Step 1: Write failing tests** hitting the endpoints via `flask_app.test_client()` with a logged-in Admin (fixture logs in via `login_manager` request loader using session `['_user_id']`).
- [ ] **Step 2:** Run pytest → FAIL. Implement blueprints. KPI endpoints use SQL aggregates:
```python
done = q.filter(Task.status == 'Done', Task.is_deleted == 0)
on_time = done.filter(Task.end_date <= Task.original_end_date).count()
avg_days = db.session.query(func.avg(datediff_expr))  # dialect-aware: julianday on sqlite, datediff on oracle
```
- [ ] **Step 3:** pytest → PASS. Commit: `feat: department/room admin API + KPI aggregation endpoints with tests`

### Task 6: Light theme + app shell (sidebar/topbar)

**Files:**
- Rewrite: `frontend/src/styles.css` (tokens only + base)
- Create: `frontend/src/app/shell/shell.ts|.html|.css`
- Modify: `frontend/src/app/app.routes.ts` (shell as parent route with lazy children)
- Delete later (Task 7-8): dashboard mega-page

- [ ] **Step 1: Rewrite `styles.css`** with tokens:
```css
:root {
  --bg: #f4f6f9; --surface: #ffffff; --surface-2: #f8fafc;
  --border: #e2e8f0; --text: #1e293b; --text-2: #64748b;
  --accent: #2563eb; --accent-soft: #eff6ff;
  --success: #16a34a; --warning: #d97706; --danger: #dc2626;
  --radius: 10px; --shadow: 0 1px 3px rgb(15 23 42 / .08);
  --font: 'Plus Jakarta Sans', sans-serif;
}
body { background: var(--bg); color: var(--text); font-family: var(--font); }
```
plus shared classes `.btn`, `.card`, `.badge`, `.input`, `.drawer`.
- [ ] **Step 2:** Build `Shell` component: topbar (logo, search, notifications bell, user menu) + fixed left sidebar with nav links (Dashboard, Table, Kanban, Calendar, Gantt, KPIs, Admin). CSS grid layout `grid-template-columns: 240px 1fr`; media query < 900px hides sidebar, shows bottom nav (Dashboard/Table/Kanban/KPIs/More).
- [ ] **Step 3:** Update routes: shell parent, children `dashboard` (list), `table`, `kanban`, `calendar`, `gantt` (existing), `kpis`, `admin`.
- [ ] **Step 4:** `npm run build` in `frontend/`. Commit: `feat: light theme tokens + responsive app shell`

### Task 7: Task store + services

**Files:**
- Create: `frontend/src/app/services/task.store.ts` (signals store)
- Modify: `frontend/src/app/services/task.service.ts`
- Create: `frontend/src/app/services/polling.service.ts`
- Create: `frontend/src/app/services/org.service.ts` (departments/rooms/users)

**Interfaces:**
- Produces: `TaskStore` — `tasks = signal<Task[]>`, `filters = signal<TaskFilters>`, `load()`, `update(id, patch)`, computed `byStatus(status)`; `PollingService.register(fn, intervalMs)` with `document.visibilitychange` pause; `OrgService.getTree()`, `.users`, `.createDepartment(...)` etc.

- [ ] **Step 1:** Implement `TaskStore` with signals; filters: `{departmentId?, roomId?, assigneeId?, status?, from?, to?, search?}`. `load()` calls `GET /api/tasks` with query params and applies client-side filter compute.
- [ ] **Step 2:** Implement `PollingService`: adaptive interval (5s visible, paused hidden), single shared timer.
- [ ] **Step 3:** Implement `OrgService` endpoints matching Task 5 API.
- [ ] **Step 4:** `npm run build`. Commit: `feat: signals task store, adaptive polling, org service`

### Task 8: Kanban page (enhanced)

**Files:**
- Create: `frontend/src/app/pages/kanban/kanban.ts|.html|.css` (new route, reuse drag-drop logic from old dashboard before deleting it)

- [ ] **Step 1:** Columns Pending/Working/Done/Incomplete; cards show name, assignee avatar chip, dates, progress bar, priority badge. Drag-drop update via `TaskStore.update(id, {status})` → `PUT /api/tasks/<id>`.
- [ ] **Step 2:** Swimlanes toggle: none | assignee | room | priority (grouping done client-side from store).
- [ ] **Step 3:** Column filter chips (assignee, room) + WIP count badge per column.
- [ ] **Step 4:** Responsive: columns become horizontal-scroll snap cards on mobile.
- [ ] **Step 5:** `npm run build`; manual smoke drag-drop. Commit: `feat: rebuilt Kanban with swimlanes, filters, WIP badges`

### Task 9: Table page (new)

**Files:**
- Create: `frontend/src/app/pages/table/table.ts|.html|.css`

- [ ] **Step 1:** Grid of tasks: columns Name, Status (inline select), Progress (inline number), Assignee (inline select from OrgService users), Dept/Room, Start/End, Actions. Sorting on all columns; filter bar bound to `TaskStore.filters`.
- [ ] **Step 2:** Column visibility menu; CSV export button (client-side Blob).
- [ ] **Step 3:** Mobile: grid collapses to stacked cards (CSS only).
- [ ] **Step 4:** `npm run build`; smoke. Commit: `feat: spreadsheet table view with inline edit, filters, CSV export`

### Task 10: KPI page

**Files:**
- Create: `frontend/src/app/pages/kpis/kpis.ts|.html|.css`
- `npm i chart.js` in `frontend/`

- [ ] **Step 1:** Filter bar (date range, department, person) → calls `/api/kpi/*`. Top cards: on-time %, overdue, avg completion, throughput totals.
- [ ] **Step 2:** Charts: line (created vs completed), doughnut (status distribution), horizontal bar (department rollup). CSV export of current rollup.
- [ ] **Step 3:** Responsive: charts stack on mobile; height via `ResizeObserver`.
- [ ] **Step 4:** `npm run build`; smoke with seeded data. Commit: `feat: KPI dashboard with charts and filters`

### Task 11: Admin user management + org tree

**Files:**
- Create: `frontend/src/app/pages/admin/admin.ts|.html|.css`

- [ ] **Step 1:** Departments/rooms tree view (from `GET /api/departments` nested payload); CRUD department/room (name, head/lead select); assign users by drag or select into dept/room.
- [ ] **Step 2:** Users table: create/edit/deactivate users, set role, dept, room, reset password — action buttons disabled per `can_manage_user` equivalent client check from `GET /api/me` + role.
- [ ] **Step 3:** Guard: `admin` route requires role Admin/Manager; backend enforces anyway (Task 5).
- [ ] **Step 4:** `npm run build`; smoke. Commit: `feat: admin user & org management with hierarchy tree`

### Task 12: Dashboard rebuild + cleanup + verification

**Files:**
- Rewrite: `frontend/src/app/pages/dashboard/` (slim down to list view only, using TaskStore; move task-drawer + chat into `frontend/src/app/shared/task-drawer/`, `shared/chat/`)
- Modify: `backend/models.py` (add indexes), `backend/routes/tasks_crud.py` (pagination)

- [ ] **Step 1:** Rebuild dashboard as simple list view (filters, create button, rows open shared task drawer). Delete old mega dashboard.ts/html/css content not reused.
- [ ] **Step 2:** Add indexes: `db.Index('ix_task_status', Task.status)`, `ix_task_assignee`, `ix_task_end_date`, `ix_task_is_deleted`; paginate `GET /api/tasks` with `?page&per_page` (default 50) and return `{items, total}`; update `TaskService` + `TaskStore` accordingly.
- [ ] **Step 3:** Full verification: `pytest backend/tests -v` all pass; `npm run build` green; run `python run_app.py` and manually smoke: login → list → kanban drag → table inline edit → kpi load → admin CRUD user → mobile width (browser devtools 400px).
- [ ] **Step 4:** Commit: `feat: rebuilt list dashboard, pagination + indexes; final cleanup`