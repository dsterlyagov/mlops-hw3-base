"""Native checkpoint lifecycle and single-process conversation guard."""

import os
from contextlib import asynccontextmanager

from fastapi import HTTPException


@asynccontextmanager
async def open_checkpointer():
    dsn = os.getenv("EMPATH_DATABASE_URL")
    if not dsn:
        yield None
        return
    from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver

    async with AsyncPostgresSaver.from_conn_string(dsn) as saver:
        await saver.setup()
        yield saver


@asynccontextmanager
async def conversation_guard(active: set, conversation_id):
    if conversation_id is None:
        yield
        return
    if conversation_id in active:
        raise HTTPException(409, "Conversation is busy")
    active.add(conversation_id)
    try:
        yield
    finally:
        active.remove(conversation_id)


def graph_options(conversation_id):
    if conversation_id is None:
        return {}
    return {"config": {"configurable": {"thread_id": str(conversation_id)}}}
