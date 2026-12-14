"""Trusted identity and conversation namespaces for the local teaching service."""

import hashlib
import hmac
import json
import os
from dataclasses import dataclass, field
from uuid import UUID

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field
from typing import Literal


class Identity(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    user_id: str = Field(min_length=1, max_length=128)
    tenant_id: str = Field(min_length=1, max_length=128)
    role: Literal["user", "operator"]


@dataclass(frozen=True)
class Auth:
    tokens: dict[str, Identity] = field(repr=False)
    local: bool = False

    @classmethod
    def from_env(cls):
        raw = os.getenv("EMPATH_AUTH_TOKENS")
        if not raw:
            if os.getenv("EMPATH_INSECURE_LOCAL") == "1":
                return cls({}, local=True)
            raise RuntimeError("Configure EMPATH_AUTH_TOKENS or explicit local mode")
        try:
            parsed = json.loads(raw)
            if not isinstance(parsed, dict) or not parsed:
                raise ValueError
            if any(not isinstance(k, str) or len(k) < 24 or not k.isascii()
                   or any(c.isspace() for c in k) for k in parsed):
                raise ValueError
            return cls({k: Identity.model_validate(v) for k, v in parsed.items()})
        except Exception:
            raise RuntimeError("Invalid authentication configuration") from None

    def authenticate(self, authorization: str | None) -> Identity | None:
        if self.local:
            return None
        if authorization and authorization.startswith("Bearer "):
            supplied = authorization[7:].encode()
            for token, identity in self.tokens.items():
                if hmac.compare_digest(supplied, token.encode()):
                    return identity
        raise HTTPException(401, "Authentication required",
                            headers={"WWW-Authenticate": "Bearer"})


def thread_key(identity: Identity | None, conversation_id: UUID | None):
    if identity is None or conversation_id is None:
        return conversation_id
    # Include role to prevent a downgraded operator from reading privileged history.
    data = json.dumps([identity.tenant_id, identity.user_id, identity.role,
                       str(conversation_id)], separators=(",", ":"))
    return "auth-v1:" + hashlib.sha256(data.encode()).hexdigest()
