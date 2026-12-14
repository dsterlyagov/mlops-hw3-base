"""Request journal: atomic claim, terminal result, and scoped replay."""

import hashlib
import json
import os
from contextlib import asynccontextmanager
from uuid import uuid4

from fastapi import HTTPException

from empath.security import thread_key
from empath.observability import span


class Journal:
    def __init__(self, dsn=None):
        self.dsn = dsn
        self.rows = {}  # explicit stateless development mode only

    @asynccontextmanager
    async def connection(self):
        from psycopg import AsyncConnection
        from psycopg.rows import dict_row

        async with await AsyncConnection.connect(self.dsn, row_factory=dict_row,
                connect_timeout=5, options="-c statement_timeout=5000 -c lock_timeout=5000") as conn:
            yield conn

    async def setup(self):
        if self.dsn:
            async with self.connection() as conn:
                await conn.execute('''CREATE TABLE IF NOT EXISTS empath_requests (
                    scope text NOT NULL, idem_key text NOT NULL,
                    request_id text UNIQUE NOT NULL, payload_hash text NOT NULL,
                    status text NOT NULL, result jsonb, error text,
                    created_at timestamptz NOT NULL DEFAULT now(),
                    updated_at timestamptz NOT NULL DEFAULT now(),
                    PRIMARY KEY (scope, idem_key))''')

    async def claim(self, identity, key, body):
        if key is not None and (not 1 <= len(key) <= 128 or not key.isascii()
                                or any(c.isspace() for c in key)):
            raise HTTPException(422, 'Invalid Idempotency-Key')
        scope = str(thread_key(identity, 'request-journal'))
        # Separate generated keys from client-supplied keys.
        key = 'client:' + key if key is not None else 'server:' + str(uuid4())
        digest = hashlib.sha256(body.model_dump_json().encode()).hexdigest()
        row = dict(scope=scope, idem_key=key, request_id=str(uuid4()),
                   payload_hash=digest, status='running', result=None, error=None)
        if self.dsn:
            async with self.connection() as conn:
                cur = await conn.execute('''INSERT INTO empath_requests
                    (scope, idem_key, request_id, payload_hash, status)
                    VALUES (%s,%s,%s,%s,'running') ON CONFLICT (scope, idem_key)
                    DO NOTHING RETURNING *''', (scope, key, row['request_id'], digest))
                fresh = await cur.fetchone()
                if fresh:
                    return fresh, True
                cur = await conn.execute('SELECT * FROM empath_requests WHERE scope=%s AND idem_key=%s', (scope,key))
                old = await cur.fetchone()
        else:
            old = self.rows.setdefault((scope,key), row)
            if old is row:
                return row, True
        if old['payload_hash'] != digest:
            raise HTTPException(409, 'Idempotency key payload mismatch')
        if old['status'] == 'running':
            raise HTTPException(409, 'Request already running')
        return old, False

    async def finish(self, row, status, result=None, error=None):
        with span("journal.finish", **{"request.outcome": status}):
            return await self._finish(row, status, result, error)

    async def _finish(self, row, status, result=None, error=None):
        if self.dsn:
            from psycopg.types.json import Jsonb
            async with self.connection() as conn:
                await conn.execute('''UPDATE empath_requests SET status=%s,result=%s,
                    error=%s,updated_at=now() WHERE request_id=%s AND status='running' ''',
                    (status, Jsonb(result) if result is not None else None, error, row['request_id']))
        else:
            if row['status'] == 'running':
                row.update(status=status, result=result, error=error)

    async def get(self, identity, request_id):
        scope = str(thread_key(identity, 'request-journal'))
        if self.dsn:
            async with self.connection() as conn:
                cur = await conn.execute('SELECT * FROM empath_requests WHERE scope=%s AND request_id=%s', (scope,request_id))
                row = await cur.fetchone()
        else:
            row = next((r for r in self.rows.values() if r['scope']==scope and r['request_id']==request_id),None)
        if row is None:
            raise HTTPException(404, 'Request not found')
        return {k: row[k] for k in ('request_id','status','result','error')}


async def open_journal():
    journal = Journal(os.getenv('EMPATH_DATABASE_URL'))
    await journal.setup()
    return journal
