"""Hume callback authentication.

POST /v1/agents/hume/callback accepted any caller. The callback URL submitted to Hume now carries
HUME_CALLBACK_SECRET as ?token=, and the route rejects requests whose token does not match
(and every request when no secret is configured).
"""

import os

os.environ.setdefault('ENCRYPTION_SECRET', 'omi_ZwB2ZNqB2HHpMK6wStk7sTpavJiPTFg7gXUHnc4tFABPU6pZ2c2DKgehtfgi4RZv')

from urllib.parse import parse_qs, urlsplit  # noqa: E402

from utils.other.hume import CALLBACK_TOKEN_PARAM, HumeClient  # noqa: E402


def test_unconfigured_secret_rejects_everything():
    client = HumeClient(api_key='k', callback_url='https://api.example/v1/agents/hume/callback')
    assert not client.is_callback_configured()
    assert not client.verify_callback_token(None)
    assert not client.verify_callback_token('')
    assert not client.verify_callback_token('anything')
    # No secret: callback URL is left untouched.
    assert client.signed_callback_url() == 'https://api.example/v1/agents/hume/callback'


def test_blank_secret_counts_as_unconfigured():
    client = HumeClient(api_key='k', callback_url='https://x/cb', callback_secret='   ')
    assert not client.is_callback_configured()
    assert not client.verify_callback_token('   ')


def test_token_must_match_secret():
    client = HumeClient(api_key='k', callback_url='https://x/cb', callback_secret='s3cret')
    assert client.is_callback_configured()
    assert client.verify_callback_token('s3cret')
    assert not client.verify_callback_token('s3cre')
    assert not client.verify_callback_token('s3cret ')
    assert not client.verify_callback_token(None)


def test_signed_callback_url_carries_token_and_keeps_existing_query():
    client = HumeClient(api_key='k', callback_url='https://x/cb?env=prod&token=stale', callback_secret='a b&c')
    url = client.signed_callback_url()
    assert url is not None
    parts = urlsplit(url)
    assert parts.path == '/cb'
    query = parse_qs(parts.query)
    assert query['env'] == ['prod']
    assert query[CALLBACK_TOKEN_PARAM] == ['a b&c']
    assert client.verify_callback_token(query[CALLBACK_TOKEN_PARAM][0])


# --- route: the token gate runs before the payload is processed ---


def _client(monkeypatch, secret):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from routers import agents

    processed = []
    monkeypatch.setattr(
        agents.hume, 'get_hume', lambda: HumeClient(api_key='k', callback_url='https://x/cb', callback_secret=secret)
    )
    monkeypatch.setattr(agents, 'process_user_expression_measurement_callback', lambda *a: processed.append(a))
    app = FastAPI()
    app.include_router(agents.router)
    return TestClient(app), processed


_PAYLOAD = {'job_id': 'j1', 'status': 'COMPLETED'}


def test_route_rejects_when_secret_unset(monkeypatch):
    client, processed = _client(monkeypatch, None)
    resp = client.post('/v1/agents/hume/callback?token=anything', json=_PAYLOAD)
    assert resp.status_code == 503
    assert processed == []


def test_route_rejects_missing_or_wrong_token(monkeypatch):
    client, processed = _client(monkeypatch, 's3cret')
    assert client.post('/v1/agents/hume/callback', json=_PAYLOAD).status_code == 401
    assert client.post('/v1/agents/hume/callback?token=nope', json=_PAYLOAD).status_code == 401
    assert processed == []


def test_route_accepts_matching_token(monkeypatch):
    client, processed = _client(monkeypatch, 's3cret')
    resp = client.post('/v1/agents/hume/callback?token=s3cret', json=_PAYLOAD)
    assert resp.status_code == 200
    assert len(processed) == 1
