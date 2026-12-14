"""NimbusDesk public contracts, shared by the HTTP client and service."""
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

Service = Literal['upload', 'auth', 'search']
Priority = Literal['P1', 'P2', 'P3']


class ProposalInput(BaseModel):
    model_config = ConfigDict(extra='forbid')
    service_id: Service
    subject: str = Field(min_length=1, max_length=200)
    description: str = Field(min_length=1, max_length=4000)
    priority: Priority = 'P3'

    @field_validator('subject', 'description')
    @classmethod
    def nonblank(cls, value):
        if not value.strip():
            raise ValueError('blank text')
        return value


class Confirmation(BaseModel):
    model_config = ConfigDict(extra='forbid')
    proposal_id: UUID
    idempotency_key: str = Field(pattern=r'^[A-Za-z0-9_.:-]{1,128}$')
