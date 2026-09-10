import pytest

from backend.app import app as flask_app
from backend.models import db, User, Task, Department, Room
from backend.permissions import (
    can_manage_user, user_role_level, visible_users, scoped_tasks
)


@pytest.fixture
def app():
    flask_app.config['TESTING'] = True
    with flask_app.app_context():
        db.create_all()
        yield flask_app
        db.session.remove()
        db.drop_all()


def make_user(name, role='Staff', dept=None, room=None, manager=None):
    u = User(username=name, email=f'{name}@x.vn', password_hash='x', role=role)
    u.department_id = dept.id if dept else None
    u.room_id = room.id if room else None
    u.manager_id = manager.id if manager else None
    db.session.add(u)
    db.session.commit()
    return u


def make_task(name, **kw):
    t = Task(name=name, start_date=kw.get('start') or __import__('datetime').datetime(2026, 1, 1),
             end_date=kw.get('end') or __import__('datetime').datetime(2026, 1, 2),
             original_end_date=kw.get('end') or __import__('datetime').datetime(2026, 1, 2))
    for k, v in kw.items():
        if k not in ('start', 'end'):
            setattr(t, k, v)
    db.session.add(t)
    db.session.commit()
    return t


def test_department_head_can_manage_same_dept(app):
    d = Department(name='IT')
    db.session.add(d)
    db.session.commit()
    head = make_user('head', dept=d)
    d.head_user_id = head.id
    db.session.commit()
    staff = make_user('staff1', dept=d)
    other = make_user('other')
    assert can_manage_user(head, staff) is True
    assert can_manage_user(head, other) is False
    assert user_role_level(head) == 2


def test_room_lead_can_manage_own_room(app):
    d = Department(name='IT')
    r = Room(name='Room1', department=d)
    db.session.add_all([d, r])
    db.session.commit()
    lead = make_user('lead', room=r)
    r.lead_user_id = lead.id
    db.session.commit()
    member = make_user('member', dept=d, room=r)
    outsider = make_user('outsider')
    assert can_manage_user(lead, member) is True
    assert can_manage_user(lead, outsider) is False


def test_admin_manages_all(app):
    admin = make_user('admin', role='Admin')
    target = make_user('anyone')
    assert can_manage_user(admin, target) is True


def test_manager_manages_own_subordinates(app):
    mgr = make_user('mgr', role='Manager')
    sub = make_user('sub', manager=mgr)
    other = make_user('other2')
    assert can_manage_user(mgr, sub) is True
    assert can_manage_user(mgr, other) is False


def test_scoped_tasks_limits_staff_to_own(app):
    staff = make_user('staff9')
    other = make_user('other9')
    own = make_task('own', assignee_id=staff.id)
    assigner_own = make_task('assigned_by_staff', assigner_id=staff.id)
    other_task = make_task('other', assignee_id=other.id)
    got = scoped_tasks(staff).all()
    got_ids = {t.id for t in got}
    assert own.id in got_ids
    assert assigner_own.id in got_ids
    assert other_task.id not in got_ids


def test_visible_users_for_head(app):
    d = Department(name='KHTC')
    db.session.add(d)
    db.session.commit()
    head = make_user('head2', dept=d)
    d.head_user_id = head.id
    db.session.commit()
    member = make_user('member2', dept=d)
    outside = make_user('outside2')
    ids = {u.id for u in visible_users(head).all()}
    assert member.id in ids
    assert outside.id not in ids
