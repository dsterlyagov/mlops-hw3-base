import sqlite3
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from empath.apps.nimbusdesk import tools
from empath.apps.nimbusdesk.service import create_service
from empath.security import Auth, Identity

TOKENS = {name: name * 30 for name in ('alice', 'anton', 'olga', 'boris')}
IDENTITIES = {TOKENS[name]: Identity(user_id=name, tenant_id='borealis' if name == 'boris' else 'aurora', role='operator' if name == 'olga' else 'user') for name in TOKENS}
DRAFT = {'service_id': 'upload', 'subject': 'Slow upload', 'description': 'Needs help', 'priority': 'P2'}


def headers(name='alice'):
    return {'Authorization': 'Bearer ' + TOKENS[name]}


@pytest.fixture
def service(tmp_path):
    db = tmp_path / 'tickets.sqlite3'
    return TestClient(create_service(db_path=db, auth=Auth(IDENTITIES))), db


def propose(client, body=DRAFT, name='alice'):
    result = client.post('/proposals', json=body, headers=headers(name))
    assert result.status_code == 201
    return result.json()['proposal_id']


def confirm(client, pid, key='key1', name='alice'):
    return client.post('/tickets/confirm', json={'proposal_id': pid, 'idempotency_key': key}, headers=headers(name))


def count(db):
    with sqlite3.connect(db) as conn:
        return conn.execute('SELECT count(*) FROM tickets').fetchone()[0]


def test_access(service):
    client, _ = service
    assert client.get('/account').status_code == 401
    assert client.get('/account', headers=headers()).json()['plan'] == 'Team'
    assert client.get('/account', headers=headers('boris')).json()['plan'] == 'Business'
    assert client.get('/status/upload', headers=headers()).json()['incident_id'] == 'INC-17'
    assert client.get('/status/auth', headers=headers('boris')).json()['incident_id'] == 'INC-23'
    assert client.get('/status/invalid', headers=headers()).status_code == 422
    assert client.get('/tickets/T101', headers=headers()).status_code == 404
    assert client.get('/tickets/T101', headers=headers('olga')).status_code == 200
    assert client.get('/tickets/T200', headers=headers('olga')).status_code == 404


def test_confirmation_and_replay(service):
    client, db = service
    client.get('/health')
    pid = propose(client)
    assert count(db) == 3
    assert confirm(client, pid, name='anton').status_code == 404
    first = confirm(client, pid)
    assert first.status_code == 200
    assert confirm(client, pid).json() == first.json()
    assert confirm(client, pid, 'other').status_code == 409
    assert count(db) == 4
    assert client.get('/tickets/' + first.json()['ticket_id'], headers=headers()).json()['subject'] == DRAFT['subject']
    pid2 = propose(client)
    assert confirm(client, pid2).status_code == 409


def test_superseded_and_validation(service):
    client, db = service
    client.get('/health')
    old = propose(client)
    new = propose(client, {**DRAFT, 'subject': 'Revised'})
    assert client.get('/proposals/latest', headers=headers()).json()['proposal_id'] == new
    assert confirm(client, old).status_code == 409
    assert client.post('/proposals', json={**DRAFT, 'tenant_id': 'borealis'}, headers=headers()).status_code == 422
    assert count(db) == 3


def test_commit_then_error_restart(tmp_path):
    db = tmp_path / 'persist.sqlite3'
    a = TestClient(create_service(db_path=db, auth=Auth(IDENTITIES), lost_response=True))
    pid = propose(a)
    assert confirm(a, pid).status_code == 503
    b = TestClient(create_service(db_path=db, auth=Auth(IDENTITIES)))
    b.get('/health')
    assert confirm(b, pid).status_code == 200
    assert count(db) == 4


def test_concurrent_confirm(service):
    client, db = service
    pid = propose(client)
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(lambda _: confirm(client, pid), range(4)))
    assert all(r.status_code == 200 for r in results)
    assert len({r.json()['ticket_id'] for r in results}) == 1
    assert count(db) == 4


def test_tool_contract(monkeypatch):
    seen = []
    who = IDENTITIES[TOKENS['alice']]
    def fake(method, path, identity, body=None):
        seen.append((method, path, identity, body))
        return {'ok': True}
    monkeypatch.setattr(tools, 'call', fake)
    funcs = {f.__name__: f for f in tools.make_tools(tools.NAMES, who)}
    assert 'create_ticket' not in funcs
    assert funcs['get_ticket']('../account')['error']
    assert funcs['get_service_status']('invalid')['error']
    assert not seen
    funcs['get_account']()
    funcs['propose_ticket'](**DRAFT)
    assert seen[0][2] == who and seen[1][1] == '/proposals'
