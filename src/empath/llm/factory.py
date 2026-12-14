"""Create standard LangChain chat models."""

import os
from typing import TYPE_CHECKING

from empath.config import ConfigError, ModelConfig

if TYPE_CHECKING:
    from langchain_core.language_models import BaseChatModel


def create_model(config: ModelConfig) -> "BaseChatModel":
    key = os.environ.get(config.api_key_env)
    if not key:
        raise ConfigError(f"Missing credential variable: {config.api_key_env}")
    parameters = {"timeout": 30, "max_tokens": 2000, **config.parameters}
    parameters["max_retries"] = 0
    if config.provider == "moonshot":
        from langchain_moonshot import ChatMoonshot

        parameters.setdefault("reasoning_effort", "low")
        return ChatMoonshot(
            model=config.name, base_url=config.base_url, api_key=key, **parameters
        )
    if config.provider == "openai_compatible":
        from langchain_openai import ChatOpenAI

        return ChatOpenAI(
            model=config.name, base_url=config.base_url, api_key=key, **parameters
        )
    from langchain.chat_models import init_chat_model

    return init_chat_model(
        model=config.name, model_provider="openai", api_key=key, **parameters
    )
