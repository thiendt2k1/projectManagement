from datetime import datetime, timedelta
from flask import Blueprint, request, jsonify
from flask_login import login_required, current_user
from sqlalchemy import func, case
from backend.models import db, Task, Department
from backend.permissions import scoped_tasks

kpi_bp = Blueprint('kpi', __name__)


def _parse_date(name, default):
    raw = request.args.get(name)
    if not raw:
        return default
    try:
        return datetime.strptime(raw, '%Y-%m-%d')
    except ValueError:
        return default


def _base_query():
    q = scoped_tasks(current_user).filter(Task.is_deleted == 0)
    department_id = request.args.get('department_id', type=int)
    user_id = request.args.get('user_id', type=int)
    if department_id:
        q = q.filter(
            (Task.department_id == department_id) |
            (Task.assignee.has(department_id=department_id))
        )
    if user_id:
        q = q.filter(Task.assignee_id == user_id)
    return q


@kpi_bp.route('/api/kpi/summary')
@login_required
def kpi_summary():
    start = _parse_date('from', datetime(2000, 1, 1))
    end = _parse_date('to', datetime(2100, 1, 1))
    q = _base_query().filter(Task.created_at >= start)

    total = q.filter(Task.created_at <= end).count()
    done = q.filter(Task.status == 'Done', Task.created_at <= end)
    total_done = done.count()
    on_time = done.filter(Task.end_date <= Task.original_end_date).count()
    overdue = q.filter(
        Task.status != 'Done',
        Task.end_date < datetime.utcnow(),
        Task.created_at <= end,
    ).count()

    dialect = db.engine.dialect.name
    if dialect == 'oracle':
        days_expr = func.avg(Task.end_date - Task.original_end_date)
    else:
        days_expr = func.avg(func.julianday(Task.end_date) - func.julianday(Task.original_end_date))

    avg_completion = db.session.query(days_expr).filter(
        Task.id.in_([t.id for t in done.all()] or [0])
    ).scalar() if total_done else 0

    return jsonify({
        'total_created': total,
        'total_done': total_done,
        'on_time_pct': round(on_time / total_done * 100) if total_done else 0,
        'overdue_count': overdue,
        'avg_completion_days': round(float(avg_completion), 1) if avg_completion else 0,
    })


@kpi_bp.route('/api/kpi/throughput')
@login_required
def kpi_throughput():
    start = _parse_date('from', datetime.utcnow() - timedelta(days=90))
    end = _parse_date('to', datetime.utcnow())

    q = _base_query()
    created = q.filter(Task.created_at >= start, Task.created_at <= end).all()
    completed = q.filter(Task.status == 'Done', Task.end_date >= start, Task.end_date <= end).all()

    days = max((end - start).days, 1)
    bucket_days = max(days // 12, 1)
    labels = []
    created_counts = []
    completed_counts = []
    cur = start
    while cur <= end:
        nxt = cur + timedelta(days=bucket_days)
        labels.append(cur.strftime('%d/%m'))
        created_counts.append(sum(1 for t in created if cur <= t.created_at < nxt))
        completed_counts.append(sum(1 for t in completed if cur <= t.end_date < nxt))
        cur = nxt

    return jsonify({'labels': labels, 'created': created_counts, 'completed': completed_counts})


@kpi_bp.route('/api/kpi/status_distribution')
@login_required
def kpi_status_distribution():
    rows = _base_query().with_entities(Task.status, func.count(Task.id)).group_by(Task.status).all()
    return jsonify({status: count for status, count in rows})


@kpi_bp.route('/api/kpi/departments')
@login_required
def kpi_departments():
    start = _parse_date('from', datetime(2000, 1, 1))
    end = _parse_date('to', datetime(2100, 1, 1))
    out = []
    for dept in Department.query.all():
        q = Task.query.filter(
            Task.is_deleted == 0,
            Task.created_at >= start, Task.created_at <= end,
            (Task.department_id == dept.id) | (Task.assignee.has(department_id=dept.id)),
        )
        total = q.count()
        done = q.filter(Task.status == 'Done')
        total_done = done.count()
        out.append({
            'id': dept.id,
            'name': dept.name,
            'total': total,
            'done': total_done,
            'completion_pct': round(total_done / total * 100) if total else 0,
        })
    return jsonify(out)
