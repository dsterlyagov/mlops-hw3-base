from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from empath.main import main


def test_main(monkeypatch, capsys):
    monkeypatch.setattr("empath.main.load_config", lambda _: SimpleNamespace(agent=SimpleNamespace(skills=[], subagents=[])))
    model = Mock()
    model.invoke.return_value = {"messages": [SimpleNamespace(content="hello")]}
    monkeypatch.setattr("empath.main.create_agent", lambda _: model)
    assert main(["hello"]) == 0
    model.invoke.assert_called_once_with(
        {"messages": [{"role": "user", "content": "hello"}]}
    )
    assert capsys.readouterr().out == "hello\n"


def test_unknown_argument():
    with pytest.raises(SystemExit) as error:
        main(["--unknown"])
    assert error.value.code == 2


def test_model_failure_is_safe(monkeypatch, capsys):
    monkeypatch.setattr("empath.main.load_config", lambda _: SimpleNamespace(agent=SimpleNamespace(skills=[], subagents=[])))
    model = Mock()
    model.invoke.side_effect = RuntimeError("secret-key")
    monkeypatch.setattr("empath.main.create_agent", lambda _: model)
    assert main(["hello"]) == 1
    assert "secret-key" not in capsys.readouterr().err
