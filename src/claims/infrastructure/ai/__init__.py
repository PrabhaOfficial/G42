"""Language-model adapters. Only this package calls an AI service."""

from claims.application.ports import LanguageModel
from claims.infrastructure.ai.images import load_image
from claims.infrastructure.ai.openai_compatible import OpenAICompatibleModel
from claims.infrastructure.ai.settings import AiConfigError, AiSettings, load_ai_settings


def build_language_model(settings: AiSettings | None = None) -> LanguageModel:
    """Every supported service speaks the OpenAI chat-completions API; the profile picks which one."""
    return OpenAICompatibleModel(settings or load_ai_settings())


__all__ = [
    "AiConfigError",
    "AiSettings",
    "OpenAICompatibleModel",
    "build_language_model",
    "load_ai_settings",
    "load_image",
]
