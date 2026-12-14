"""Fixed HTTP routes, trusted identity and no model-controlled credentials."""
import os
from urllib.parse import quote

import httpx
from fastapi import HTTPException

from empath.apps.nimbusdesk.contracts import Priority, ProposalInput, Service
from empath.security import Auth

NAMES = {'get_account', 'get_service_status', 'get_ticket', 'propose_ticket'}


def call(method, path, identity, body=None):
    if identity is None:
        raise HTTPException(401, 'NimbusDesk requires authentication')
    auth = Auth.from_env()
    token = next((key for key, value in auth.tokens.items() if value == identity), None)
    if not token:
        raise HTTPException(401, 'NimbusDesk identity unavailable')
    try:
        with httpx.Client(base_url=os.getenv('NIMBUS_URL', 'http://127.0.0.1:8001'),
                          timeout=5, follow_redirects=False, trust_env=False) as client:
            response = client.request(method, path, json=body,
                                      headers={'Authorization': f'Bearer {token}'})
            if response.status_code >= 400:
                code = response.status_code if response.status_code in (401, 404, 409, 422, 429) else 503
                raise HTTPException(code, 'NimbusDesk operation unavailable')
            response.raise_for_status()
            return response.json()
    except (httpx.HTTPError, ValueError):
        raise HTTPException(503, 'NimbusDesk unavailable') from None


def make_tools(names, identity):
    def safe(method, path, body=None):
        try:
            return call(method, path, identity, body)
        except HTTPException as exc:
            return {'error': 'NimbusDesk operation unavailable', 'status': exc.status_code}

    def get_account() -> dict:
        """Read the current account and plan of the authenticated organization."""
        return safe('GET', '/account')

    def get_service_status(service_id: Service) -> dict:
        """Read current service status in the authenticated organization's region."""
        if service_id not in ('upload', 'auth', 'search'):
            return {'error': 'Invalid service'}
        return safe('GET', '/status/' + service_id)

    def get_ticket(ticket_id: str) -> dict:
        """Read a ticket only if the authenticated identity may access it."""
        if not ticket_id or len(ticket_id) > 100 or not all(c.isascii() and (c.isalnum() or c == '-') for c in ticket_id):
            return {'error': 'Invalid ticket identifier'}
        return safe('GET', '/tickets/' + quote(ticket_id, safe=''))

    def propose_ticket(service_id: Service, subject: str, description: str, priority: Priority = 'P3') -> dict:
        """Prepare an immutable ticket proposal. Does not create a ticket. Client confirmation is required."""
        try:
            body = ProposalInput(service_id=service_id, subject=subject, description=description, priority=priority)
        except ValueError:
            return {'error': 'Invalid proposal'}
        return safe('POST', '/proposals', body.model_dump())

    return [fn for fn in (get_account, get_service_status, get_ticket, propose_ticket) if fn.__name__ in names]
