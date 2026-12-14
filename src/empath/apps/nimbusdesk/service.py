"""Separate teaching HTTP service; SQLite transactions protect ticket writes."""
import json
import os
import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from empath.apps.nimbusdesk.contracts import Confirmation, ProposalInput, Service
from empath.config import ROOT
from empath.security import Auth


def create_service(state_path=None, db_path=None, auth=None, lost_response=False):
    state_path = Path(state_path or ROOT / 'data/service_state.json')
    db_path = str(db_path or os.getenv('NIMBUS_DB', str(ROOT / 'data/nimbus.sqlite3')))
    app = FastAPI(title='NimbusDesk teaching service')

    @contextmanager
    def transaction():
        with closing(sqlite3.connect(db_path, timeout=5)) as db, db:
            db.row_factory = sqlite3.Row
            db.execute('BEGIN IMMEDIATE')
            db.execute('CREATE TABLE IF NOT EXISTS tickets (id TEXT PRIMARY KEY, body TEXT NOT NULL)')
            db.execute('CREATE TABLE IF NOT EXISTS proposals (id TEXT PRIMARY KEY, owner TEXT NOT NULL, body TEXT NOT NULL, status TEXT NOT NULL, ticket_id TEXT, idem TEXT, UNIQUE(owner, idem))')
            yield db

    def state():
        return json.loads(state_path.read_text(encoding='utf-8'))

    def identity(request):
        who = (auth or Auth.from_env()).authenticate(request.headers.get('Authorization'))
        if who is None or who.model_dump() not in state()['identities']:
            raise HTTPException(401, 'Authentication required')
        return who

    def owner(who):
        return json.dumps([who.tenant_id, who.user_id, who.role])

    def account(who):
        for item in state()['accounts']:
            if item['tenant_id'] == who.tenant_id:
                return item
        raise HTTPException(404, 'Account unavailable')

    def seed(db):
        for ticket in state()['tickets']:
            db.execute('INSERT OR IGNORE INTO tickets VALUES (?, ?)',
                       (ticket['ticket_id'], json.dumps(ticket, ensure_ascii=False)))

    @app.exception_handler(RequestValidationError)
    async def invalid(_request, _exc):
        return JSONResponse(status_code=422, content={'detail': 'Invalid arguments'})

    @app.get('/health')
    def health():
        with transaction() as db:
            seed(db)
        return {'status': 'ok'}

    @app.get('/account')
    def get_account(request: Request):
        return account(identity(request))

    @app.get('/status/{service_id}')
    def get_status(service_id: Service, request: Request):
        region = account(identity(request))['region']
        for item in state()['service_statuses']:
            if item['service_id'] == service_id and item['region'] == region:
                return item
        raise HTTPException(404, 'Status unavailable')

    @app.get('/tickets/{ticket_id}')
    def get_ticket(ticket_id: str, request: Request):
        who = identity(request)
        with transaction() as db:
            seed(db)
            row = db.execute('SELECT body FROM tickets WHERE id=?', (ticket_id,)).fetchone()
        if row:
            ticket = json.loads(row['body'])
            if ticket['tenant_id'] == who.tenant_id and (ticket['user_id'] == who.user_id or who.role == 'operator'):
                return ticket
        raise HTTPException(404, 'Ticket unavailable')

    @app.post('/proposals', status_code=201)
    def propose(body: ProposalInput, request: Request):
        scope = owner(identity(request))
        pid = str(uuid4())
        with transaction() as db:
            db.execute("UPDATE proposals SET status='superseded' WHERE owner=? AND status='pending'", (scope,))
            db.execute('INSERT INTO proposals (id,owner,body,status) VALUES (?,?,?,?)',
                       (pid, scope, body.model_dump_json(), 'pending'))
        return {'proposal_id': pid, 'status': 'pending', **body.model_dump()}

    @app.get('/proposals/latest')
    def latest(request: Request):
        with transaction() as db:
            row = db.execute("SELECT * FROM proposals WHERE owner=? AND status='pending'", (owner(identity(request)),)).fetchone()
        if not row:
            raise HTTPException(404, 'No pending proposal')
        return {'proposal_id': row['id'], 'status': row['status'], **json.loads(row['body'])}

    @app.post('/tickets/confirm')
    def create_ticket(body: Confirmation, request: Request):
        who = identity(request)
        scope = owner(who)
        pid = str(body.proposal_id)
        fresh = False
        with transaction() as db:
            seed(db)
            row = db.execute('SELECT * FROM proposals WHERE id=? AND owner=?', (pid, scope)).fetchone()
            if not row:
                raise HTTPException(404, 'Proposal unavailable')
            existing = db.execute('SELECT id FROM proposals WHERE owner=? AND idem=?', (scope, body.idempotency_key)).fetchone()
            if existing and existing['id'] != pid:
                raise HTTPException(409, 'Key belongs to another proposal')
            if row['status'] == 'confirmed':
                if row['idem'] != body.idempotency_key:
                    raise HTTPException(409, 'Proposal already confirmed with another key')
                tid = row['ticket_id']
            elif row['status'] == 'pending':
                tid = 'T-' + uuid4().hex
                ticket = {'ticket_id': tid, 'user_id': who.user_id, 'tenant_id': who.tenant_id,
                          **json.loads(row['body']), 'status': 'open'}
                db.execute('INSERT INTO tickets VALUES (?,?)', (tid, json.dumps(ticket, ensure_ascii=False)))
                db.execute("UPDATE proposals SET status='confirmed',ticket_id=?,idem=? WHERE id=?", (tid, body.idempotency_key, pid))
                fresh = True
            else:
                raise HTTPException(409, 'Proposal superseded')
        # Simulated lost result after durable commit, not an actual TCP disconnect.
        if fresh and lost_response:
            raise HTTPException(503, 'Simulated lost write result')
        return {'ticket_id': tid, 'proposal_id': pid, 'status': 'confirmed'}

    return app


from dotenv import load_dotenv

load_dotenv(ROOT / '.env', override=False)
app = create_service(lost_response=os.getenv('NIMBUS_LOST_RESPONSE') == '1')
