import pytest
from datetime import datetime

from backend.app import app as flask_app
from backend.models import db, User, Task, Department, Room


@pytest.fixture
def client():
    flask_app.config['TESTING'] = True
    with flask_app.test_client() as c:
        with flask_app.app_context():
            db.create_all()
            admin = User(username='root', email='root@x.vn', password_hash='x', role='Admin')
            db.session.add(admin)
            db.session.commit()
            with c.session_transaction() as sess:
                sess['_user_id'] = str(admin.id)
                sess['csrf_token'] = 'test-token'
            c._csrf = 'test-token'
            yield c
            db.session.remove()
            db.drop_all()


def post(client, url, json=None):
    return client.post(url, headers={'X-CSRF-Token': client._csrf}, json=json)


def test_create_department_and_rooms_tree(client):
    r = post(client, '/api/departments', {'name': 'CNTT'})
    assert r.status_code == 200, r.get_json()
    dept_id = r.get_json()['id']

    r = post(client, f'/api/departments/{dept_id}/rooms', {'name': 'Phong KT'})
    assert r.status_code == 200
    room_id = r.get_json()['id']

    r = client.get('/api/departments')
    tree = r.get_json()
    assert tree[0]['name'] == 'CNTT'
    assert tree[0]['rooms'][0]['name'] == 'Phong KT'


def test_assign_user_to_room_and_head(client):
    d = Department(name='CNTT')
    r1 = Room(name='KT', department=d)
    db.session.add_all([d, r1])
    db.session.commit()

    user = User(username='bob', email='bob@x.vn', password_hash='x', role='Staff')
    db.session.add(user)
    db.session.commit()

    r = post(client, f'/api/rooms/{r1.id}/users', {'user_id': user.id})
    assert r.status_code == 200
    assert db.session.get(User, user.id).room_id == r1.id

    r = post(client, f'/api/departments/{d.id}/head', {'user_id': user.id})
    assert r.status_code == 200
    assert db.session.get(Department, d.id).head_user_id == user.id


def test_kpi_summary(client):
    admin = db.session.query(User).filter_by(username='root').first()
    done = Task(name='t1', status='Done', progress=100, start_date=datetime(2026, 1, 1),
                end_date=datetime(2026, 1, 5), original_end_date=datetime(2026, 1, 10),
                assignee_id=admin.id)
    overdue = Task(name='t2', status='Working', progress=50, start_date=datetime(2026, 1, 1),
                   end_date=datetime(2026, 1, 2), original_end_date=datetime(2026, 1, 1),
                   assignee_id=admin.id)
    db.session.add_all([done, overdue])
    db.session.commit()

    r = client.get('/api/kpi/summary?from=2026-01-01&to=2026-12-31')
    data = r.get_json()
    assert r.status_code == 200
    assert data['total_done'] == 1
    assert data['on_time_pct'] == 100
    assert data['overdue_count'] == 1


def test_kpi_throughput(client):
    admin = db.session.query(User).filter_by(username='root').first()
    db.session.add(Task(name='t3', status='Done', progress=100, created_at=datetime(2026, 2, 1),
                        start_date=datetime(2026, 2, 1), end_date=datetime(2026, 2, 3),
                        original_end_date=datetime(2026, 2, 3), assignee_id=admin.id))
    db.session.commit()
    r = client.get('/api/kpi/throughput?from=2026-01-01&to=2026-12-31')
    data = r.get_json()
    assert r.status_code == 200
    assert sum(data['created']) >= 1
    assert sum(data['completed']) >= 1


def test_kpi_status_distribution(client):
    admin = db.session.query(User).filter_by(username='root').first()
    db.session.add(Task(name='t4', status='Pending', start_date=datetime(2026, 1, 1),
                        end_date=datetime(2026, 1, 2), original_end_date=datetime(2026, 1, 2),
                        assignee_id=admin.id))
    db.session.commit()
    r = client.get('/api/kpi/status_distribution')
    data = r.get_json()
    assert r.status_code == 200
    assert data.get('Pending') == 1
