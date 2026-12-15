from ..config import get_settings
from ..models import Agent
from ..security import decrypt_secret
from .base import LLMProvider
from .fake import FakeProvider
from .remote import AnthropicProvider, OllamaProvider

PROVIDERS = {"fake": FakeProvider, "ollama": OllamaProvider, "anthropic": AnthropicProvider}
DEFAULT_MODELS = {"ollama": "qwen2.5-coder:7b", "anthropic": "claude-sonnet-5-5"}


def get_provider(agent: Agent) -> LLMProvider:
    """Build the model client for one agent. The key is decrypted here and only kept in memory."""
    if agent.provider not in PROVIDERS:
        raise ValueError(f"Unknown provider: {agent.provider}")
    key = decrypt_secret(agent.api_key_ciphertext).get("api_key", "") if agent.api_key_ciphertext else ""
    cls = PROVIDERS[agent.provider]
    if agent.provider == "fake":
        return cls()
    return cls(
        model=agent.model or DEFAULT_MODELS[agent.provider],
        base_url=agent.base_url or get_settings().ollama_url,
        api_key=key, max_tokens=agent.max_tokens,
    )
