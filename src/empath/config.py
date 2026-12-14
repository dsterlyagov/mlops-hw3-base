"""Load and validate model configuration without embedding credentials."""

import os
import re
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

import yaml
from dotenv import load_dotenv
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

ROOT = Path(__file__).resolve().parents[2]
LOCAL_EMBEDDING_PROFILE = "dense-l2-max2048-v1"
VARIABLE = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}")


class ConfigError(ValueError):
    """Safe configuration diagnostic."""


class ModelConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    provider: Literal["openai", "openai_compatible", "moonshot"]
    name: str = Field(min_length=1)
    base_url: str | None = None
    api_key_env: str = Field(min_length=1)
    parameters: dict = Field(default_factory=dict)

    @model_validator(mode="after")
    def validate_endpoint(self):
        if self.provider in ("openai_compatible", "moonshot") and not self.base_url:
            raise ValueError("base_url required")
        if self.provider == "openai" and self.base_url is not None:
            raise ValueError("use openai_compatible for custom endpoints")
        allowed = {"temperature", "timeout", "max_retries", "max_tokens"}
        if self.provider == "moonshot":
            allowed.add("reasoning_effort")
            if self.parameters.get("reasoning_effort", "low") not in ("low", "high", "max"):
                raise ValueError("invalid Moonshot reasoning_effort")
        if self.parameters.keys() - allowed:
            raise ValueError("unsupported model parameters")
        if self.parameters.get("max_retries", 0) != 0:
            raise ValueError("provider retries disabled")
        timeout = self.parameters.get("timeout", 30)
        if type(timeout) not in (int, float) or not 0 < timeout <= 600:
            raise ValueError("invalid model timeout")
        maximum = self.parameters.get("max_tokens", 2000)
        if type(maximum) is not int or not 1 <= maximum <= 8192:
            raise ValueError("invalid max_tokens")
        return self


class AgentSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    system_prompt: str = "prompts/system.md"
    tools: list[Literal["calculate_sum", "search_knowledge", "get_account", "get_service_status", "get_ticket", "propose_ticket"]] = Field(default_factory=list)

    skills: list[Literal["calculation"]] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_tools(self):
        if len(self.tools) != len(set(self.tools)):
            raise ValueError("duplicate tools")
        if len(self.skills) != len(set(self.skills)):
            raise ValueError("duplicate skills")
        if "calculation" in self.skills and "calculate_sum" not in self.tools:
            raise ValueError("calculation skill requires calculate_sum")
        return self


class SubagentConfig(AgentSettings):
    name: str = Field(pattern=r"^[a-z][a-z0-9-]*$", max_length=64)
    description: str = Field(min_length=1)
    system_prompt: str = "prompts/calculation.md"
    model: ModelConfig | None = None

    @model_validator(mode="after")
    def validate_identity(self):
        if self.name == "general-purpose" or not self.description.strip():
            raise ValueError("invalid subagent identity")
        return self


class AgentConfig(AgentSettings):
    subagents: list[SubagentConfig] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_subagents(self):
        names = [agent.name for agent in self.subagents]
        if len(names) != len(set(names)):
            raise ValueError("duplicate subagents")
        return self


class RagConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    embedding_provider: Literal["openai", "local"] = "openai"
    embedding_model: str = Field(min_length=1)
    api_key_env: str | None = "OPENAI_API_KEY"
    base_url: str | None = None
    model_revision: str | None = None
    dimensions: int = Field(default=1536, ge=1, le=4096)
    top_k: int = Field(default=4, ge=1, le=20)
    context_chars: int = Field(default=4000, ge=100, le=20000)

    @model_validator(mode="after")
    def validate_embeddings(self):
        if self.embedding_provider == "local":
            if self.api_key_env is not None:
                raise ValueError("local embeddings require api_key_env: null")
            if not self.model_revision or not re.fullmatch(r"[0-9a-f]{40}", self.model_revision):
                raise ValueError("local embeddings require a pinned model revision")
            endpoint = urlsplit(self.base_url or "")
            if (endpoint.scheme not in ("http", "https") or not endpoint.hostname
                    or endpoint.username or endpoint.password or endpoint.query or endpoint.fragment
                    or not endpoint.path.rstrip("/").endswith("/v1")):
                raise ValueError("local embeddings require an HTTP(S) /v1 endpoint")
        elif not self.api_key_env or self.model_revision is not None:
            raise ValueError("OpenAI embeddings require a credential variable and no model revision")
        return self


class AppConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    model: ModelConfig
    agent: AgentConfig = Field(default_factory=AgentConfig)
    rag: RagConfig | None = None
    memory: RagConfig | None = None

    @model_validator(mode="after")
    def validate_rag(self):
        if any("search_knowledge" in a.tools for a in
               [self.agent, *self.agent.subagents]) and self.rag is None:
            raise ValueError("search_knowledge requires rag configuration")
        return self


def _resolve(value):
    if isinstance(value, dict):
        return {key: _resolve(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_resolve(item) for item in value]
    if isinstance(value, str):

        def replace(match):
            name = match.group(1)
            if not os.environ.get(name):
                raise ConfigError(f"Missing environment variable: {name}")
            return os.environ[name]

        return VARIABLE.sub(replace, value)
    return value


def load_config(path: Path) -> AppConfig:
    load_dotenv(ROOT / ".env", override=False)
    path = ROOT / path if not path.is_absolute() else path
    try:
        return AppConfig.model_validate(_resolve(yaml.safe_load(path.read_text())))
    except (OSError, yaml.YAMLError, ValidationError) as exc:
        raise ConfigError("Cannot load or validate model configuration") from exc
