# ProjectManagement Modernization — Design Spec (2026-09-10)

## Goal
Modernize the BV115 IT project-management app: cleanup of legacy code, light-theme responsive UI rebuild, enhanced Kanban + new table view, KPI dashboard, and hierarchical department/room user management.

## Stack
- Backend: Flask + SQLAlchemy (SQLite dev / Oracle prod), Flask-Login + JWT utils
- Frontend: Angular 22 (standalone components, signals), Chart.js for KPI charts, no CSS framework (CSS-variable design tokens)

## 1. Cleanup
- Delete `backend/templates/` legacy server-rendered UI.
- Remove duplicate/conflicting endpoints: `/api/tasks/list`, `/create_task`, `/delete_task` aliases. Keep canonical `/api/tasks`, `/api/tasks/create`, `/api/tasks/delete`.
- Add `.venv/`, `__pycache__/`, `uploads/`, `instance/` to `.gitignore`.
- Split `backend/routes/tasks.py` into blueprints: `tasks_crud.py`, `tasks_files.py`, `tasks_comments.py`, `tasks_integrations.py` (Google/Telegram/ICS).

## 2. Data model & permissions
- New models: `Department(id, name, head_user_id)`, `Room(id, name, department_id, lead_user_id)`.
- `User` gains nullable `department_id`, `room_id`. `Task` gains optional `department_id`.
- Permission hierarchy: Admin (all) → Department Head (own dept) → Room Lead (own room) → Staff (assigned tasks).
- Helper module `backend/permissions.py`: `require_role(...)`, `can_manage_user(actor, target)`, `visible_user_scope(actor)`, `scoped_task_query(actor)`.

## 3. UI redesign (single light theme, responsive)
- Rewrite `frontend/src/styles.css` tokens: white/slate surfaces, single accent color, spacing/typography scale. No dark theme.
- New app shell: topbar + left sidebar (Dashboard, Table, Kanban, Calendar, Gantt, KPIs, Admin); collapses to bottom nav on mobile.
- Dashboard mega-page decomposed into routed feature components sharing a signals-based task store: `kanban/`, `table/`, `calendar/`, `task-drawer/`, `chat/`, `admin/`.
- Shared UI component set: buttons, cards, badges, drawers — CSS variables.

## 4. Features
- **Kanban**: swimlanes by assignee/priority/room, WIP hints, column filters, improved drag-drop.
- **Table view**: spreadsheet-like grid — inline edit status/progress/assignee, sorting, multi-filter (dept/room/assignee/status/date), column visibility, CSV export.
- **KPI page**: on-time completion %, overdue, avg completion time, throughput (created vs completed per period), status distribution, department rollups; charts via Chart.js; filters by dept/person/date range; CSV export. Backend aggregation endpoints `/api/kpi/*` (SQL group-bys).
- **Admin user management**: CRUD users, assign dept/room, set heads/leads, org-hierarchy tree, password resets — permission-scoped.

## 5. Realtime & optimization
- Centralized `PollingService` (adaptive: pause on hidden tab, shorter interval when active).
- DB indexes on hot columns (status, assignee_id, due/end dates, is_deleted); pagination on task list; fix N+1 serialization.

## 6. Testing
- pytest for permissions, departments/rooms, KPI endpoints.
- Angular build green; manual smoke per view.

## Execution order
1. Cleanup + backend split → 2. Models + permissions → 3. Theme + shell → 4. Page rebuilds → 5. Kanban + Table → 6. KPIs → 7. Admin user mgmt → 8. Verification.