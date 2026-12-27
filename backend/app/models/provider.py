"""Chat model construction: NVIDIA NIM (or the offline demo model)."""
from __future__ import annotations

from langchain_core.language_models.chat_models import BaseChatModel

from app.config import ModelInfo, Settings
from app.models.fakes import DemoChatModel


class MissingApiKey(Exception):
    """No NVIDIA API key is configured on the backend."""


class ModelNotAllowed(Exception):
    """The requested model is not in the owner's tool-capable allowlist."""


def allowed_models(settings: Settings) -> list[ModelInfo]:
    return [m for m in settings.load_models() if m.tool_capable]


def find_model(settings: Settings, model_id: str) -> ModelInfo:
    for m in allowed_models(settings):
        if m.id == model_id:
            return m
    raise ModelNotAllowed(model_id)


def build_chat_model(settings: Settings, model_id: str, *, document_budget: bool = False) -> BaseChatModel:
    """Returns a chat model. Raises MissingApiKey before any network call when no key is set."""
    if settings.provider == "demo":
        return DemoChatModel()
    if not settings.key_configured:
        raise MissingApiKey(f"{settings.key_env_var} is not configured")
    find_model(settings, model_id)

    from langchain_nvidia_ai_endpoints import ChatNVIDIA
    from app.agent.budget import DOCUMENT_CALL_SECONDS, DOCUMENT_OUTPUT_TOKENS

    return ChatNVIDIA(
        model=model_id,
        api_key=settings.nvidia_api_key.get_secret_value(),
        temperature=0,
        usage_telemetry_enabled=False,  # send nothing to NVIDIA beyond the inference request itself
        **({"max_completion_tokens": DOCUMENT_OUTPUT_TOKENS, "timeout": DOCUMENT_CALL_SECONDS}
           if document_budget else {}),
        **({"model_kwargs": {"chat_template_kwargs": {"enable_thinking": False}}}
           if document_budget and model_id == "nvidia/nemotron-3.5-lightning-30b-a3b" else {}),
    )
