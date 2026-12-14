import pytest

from empath.config import ConfigError, load_config


def test_environment_resolution(tmp_path, monkeypatch):
    monkeypatch.setenv("TEST_MODEL", "example-model")
    path = tmp_path / "config.yml"
    path.write_text("model: {provider: openai, name: '${TEST_MODEL}', api_key_env: KEY}")
    assert load_config(path).model.name == "example-model"


@pytest.mark.parametrize(
    "body",
    [
        "provider: unknown, name: model, api_key_env: KEY",
        "provider: openai_compatible, name: model, api_key_env: KEY",
        "provider: openai, name: '${MISSING_TEST_VAR}', api_key_env: KEY",
        "provider: openai, name: model, api_key_env: KEY, parameters: {api_key: secret}",
    ],
)
def test_invalid_config(tmp_path, monkeypatch, body):
    monkeypatch.delenv("MISSING_TEST_VAR", raising=False)
    path = tmp_path / "config.yml"
    path.write_text("model: {" + body + "}")
    with pytest.raises(ConfigError) as error:
        load_config(path)
    assert "secret" not in str(error.value)
