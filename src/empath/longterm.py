"""Explicit user facts, with atomic text/vector updates in PostgreSQL."""

from empath.observability import observed
import json
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field, field_validator

from empath.rag import connect, embedding, fingerprint, vector


class FactInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    content: str = Field(min_length=1, max_length=2000)

    @field_validator("content")
    @classmethod
    def nonblank(cls, value):
        if not value.strip():
            raise ValueError("Empty fact")
        return value.strip()


class FactUpdate(FactInput):
    version: int = Field(ge=1)


class FactSearch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    query: str = Field(min_length=1, max_length=4000)

    @field_validator("query")
    @classmethod
    def nonblank(cls, value):
        if not value.strip():
            raise ValueError("Empty query")
        return value.strip()


class FactConflict(Exception):
    pass


DDL = """
CREATE TABLE IF NOT EXISTS memory_facts (
    id uuid PRIMARY KEY, tenant_id text NOT NULL, user_id text NOT NULL,
    content text NOT NULL, version integer NOT NULL DEFAULT 1,
    is_deleted boolean NOT NULL DEFAULT false,
    embedding vector, fingerprint text,
    updated_at timestamptz NOT NULL DEFAULT now()
);
"""


def owner(identity):
    if identity is None:
        raise PermissionError("Authentication required")
    return identity.tenant_id, identity.user_id


def setup(conn):
    conn.execute("SELECT pg_advisory_xact_lock(78123009)")
    conn.execute("CREATE EXTENSION IF NOT EXISTS vector")
    conn.execute(DDL)


@observed("embedding.memory")
def encode(content, config):
    return vector(embedding(config).embed_query(content), config.dimensions)


def fact(row):
    return dict(id=str(row[0]), content=row[1], version=row[2], is_deleted=row[3])


def save(identity, content, config):
    tenant, user = owner(identity)
    v = encode(content, config)
    with connect() as conn:
        setup(conn)
        row = conn.execute("""INSERT INTO memory_facts
            (id,tenant_id,user_id,content,embedding,fingerprint)
            VALUES (%s,%s,%s,%s,%s::vector,%s)
            RETURNING id,content,version,is_deleted""",
            (uuid4(), tenant, user, content, v, fingerprint(config))).fetchone()
    return fact(row)


def update(identity, fact_id: UUID, content, version, config):
    tenant, user = owner(identity)
    v = encode(content, config)
    with connect() as conn:
        setup(conn)
        row = conn.execute("""UPDATE memory_facts SET content=%s,embedding=%s::vector,
            fingerprint=%s,version=version+1,updated_at=now()
            WHERE id=%s AND tenant_id=%s AND user_id=%s
            AND NOT is_deleted AND version=%s
            RETURNING id,content,version,is_deleted""",
            (content, v, fingerprint(config), fact_id, tenant, user, version)).fetchone()
        if row is None:
            raise FactConflict
    return fact(row)


def delete(identity, fact_id: UUID, version):
    tenant, user = owner(identity)
    with connect() as conn:
        setup(conn)
        row = conn.execute("""UPDATE memory_facts SET content='',embedding=NULL,
            fingerprint=NULL,is_deleted=true,version=version+1,updated_at=now()
            WHERE id=%s AND tenant_id=%s AND user_id=%s
            AND NOT is_deleted AND version=%s
            RETURNING id,content,version,is_deleted""",
            (fact_id, tenant, user, version)).fetchone()
        if row is None:
            raise FactConflict
    return fact(row)


@observed("memory.search")
def search(identity, query, config):
    tenant, user = owner(identity)
    v = encode(query, config)
    with connect() as conn:
        setup(conn)
        rows = conn.execute("""SELECT id,content,version,is_deleted,
            CASE WHEN fingerprint=%s THEN embedding <=> %s::vector END AS distance
            FROM memory_facts WHERE tenant_id=%s AND user_id=%s
            AND NOT is_deleted AND fingerprint=%s AND embedding IS NOT NULL
            ORDER BY distance,id LIMIT %s""",
            (fingerprint(config), v, tenant, user, fingerprint(config), config.top_k)).fetchall()
    results = []
    for row in rows:
        item = fact(row)
        if len(json.dumps([*results, item], ensure_ascii=False)) > config.context_chars:
            break
        results.append(item)
    return results


def rebuild(identity, config):
    tenant, user = owner(identity)
    with connect() as conn:
        setup(conn)
        rows = conn.execute("""SELECT id,content,version FROM memory_facts
            WHERE tenant_id=%s AND user_id=%s AND NOT is_deleted""",
            (tenant, user)).fetchall()
        count = 0
        for fact_id, content, version in rows:
            v = encode(content, config)
            cur = conn.execute("""UPDATE memory_facts SET embedding=%s::vector,fingerprint=%s
                WHERE id=%s AND tenant_id=%s AND user_id=%s
                AND version=%s AND NOT is_deleted""",
                (v, fingerprint(config), fact_id, tenant, user, version))
            count += cur.rowcount
    return {"rebuilt": count}
