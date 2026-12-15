from ..config import get_settings
from .base import LLMProvider
from .fake import FakeProvider
from .remote import AnthropicProvider, OllamaProvider


def get_provider() -> LLMProvider:
    name = get_settings().llm_provider
    providers = {"fake": FakeProvider, "ollama": OllamaProvider, "anthropic": AnthropicProvider}
    if name not in providers:
        raise ValueError(f"Unknown LLM_PROVIDER: {name}")
    return providers[name]()
