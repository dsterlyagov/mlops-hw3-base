"""Default tests use explicit local mode, never real authentication credentials."""

import importlib.util
import sys
from types import ModuleType

import pytest


@pytest.fixture(autouse=True)
def local_http(monkeypatch):
    monkeypatch.setenv("EMPATH_INSECURE_LOCAL", "1")
    monkeypatch.delenv("EMPATH_AUTH_TOKENS", raising=False)


@pytest.fixture
def callback_stub(monkeypatch):
    if importlib.util.find_spec("langchain_core") is None:
        module = ModuleType("langchain_core.callbacks")
        module.BaseCallbackHandler = type("BaseCallbackHandler", (), {})
        monkeypatch.setitem(sys.modules, "langchain_core.callbacks", module)
