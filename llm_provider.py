"""Multi-provider LLM abstraction.

Supported providers:
  anthropic  Anthropic Claude (native SDK)
  openai     OpenAI (native SDK)
  gemini     Google Gemini — has a generous FREE tier (aistudio.google.com)
  ollama     Local models via Ollama — completely free, no API key needed
  new-api    Self-hosted OpenAI-compatible gateway
"""

import json
import os
from typing import Any, Optional

# Model-name tokens used to infer the provider when it isn't set explicitly
_OLLAMA_TOKENS = ("llama", "qwen", "mistral", "gemma", "phi", "deepseek")


def extract_tool_calls(provider: Optional[str], response: Any) -> list[dict[str, Any]]:
    """Extract tool/function calls from a provider-specific response object.

    Returns a list of {id, name, arguments} dicts for each tool call.
    The `id` field may be None for providers that don't assign call IDs.
    """
    provider_name = (provider or "").strip().lower()

    if provider_name in ("openai", "new-api", "gemini", "ollama"):
        tool_calls: list[dict[str, Any]] = []
        for choice in getattr(response, "choices", []) or []:
            message = getattr(choice, "message", None)
            for tc in getattr(message, "tool_calls", []) or []:
                function = getattr(tc, "function", None)
                arguments: dict[str, Any] = {}
                if function:
                    raw_args = getattr(function, "arguments", "") or ""
                    try:
                        arguments = json.loads(raw_args) if raw_args else {}
                    except json.JSONDecodeError:
                        arguments = {"raw": raw_args}
                tool_calls.append(
                    {
                        "id": getattr(tc, "id", None),
                        "name": getattr(function, "name", None),
                        "arguments": arguments,
                    }
                )

        # Gemini native SDK responses carry calls in candidates[].content.parts[]
        if provider_name == "gemini" and not tool_calls:
            for candidate in getattr(response, "candidates", []) or []:
                content = getattr(candidate, "content", None)
                for part in getattr(content, "parts", []) or []:
                    function_call = getattr(part, "function_call", None)
                    if function_call is None:
                        continue
                    tool_calls.append(
                        {
                            "id": None,
                            "name": getattr(function_call, "name", None),
                            "arguments": dict(getattr(function_call, "args", {}) or {}),
                        }
                    )
        return tool_calls

    return []


def infer_provider(model_name: Optional[str] = None, provider: Optional[str] = None) -> str:
    """Infer the LLM provider from the selected model or explicit environment value."""
    explicit_provider = (
        provider or os.getenv("LLM_PROVIDER") or os.getenv("DEFAULT_PROVIDER") or ""
    ).strip().lower()
    if explicit_provider:
        return explicit_provider

    model = (model_name or os.getenv("DEFAULT_MODEL") or os.getenv("MODEL") or "").lower()
    if not model:
        return "anthropic"

    if any(token in model for token in ("claude", "anthropic")):
        return "anthropic"
    if any(token in model for token in ("gpt", "o1", "o3", "openai")):
        return "openai"
    if any(token in model for token in ("gemini", "palm")):
        return "gemini"
    if any(token in model for token in _OLLAMA_TOKENS):
        return "ollama"

    return "anthropic"


def resolve_model(model: Optional[str] = None, provider: Optional[str] = None) -> str:
    """Resolve the final model name based on explicit input or defaults."""
    if model:
        return model

    env_model = os.getenv("DEFAULT_MODEL") or os.getenv("MODEL")
    if env_model:
        return env_model

    provider_name = infer_provider(provider=provider)
    defaults = {
        "anthropic": "claude-sonnet-4-6",
        "openai": "gpt-4.1-mini",
        "gemini": "gemini-2.0-flash",
        "ollama": "qwen2.5:7b",
        "new-api": "gpt-4.1-mini",
    }
    return defaults.get(provider_name, defaults["anthropic"])


def get_api_key(provider: Optional[str] = None) -> Optional[str]:
    provider_name = infer_provider(provider=provider)
    if provider_name == "openai":
        return os.getenv("OPENAI_API_KEY") or os.getenv("OPENAI_KEY")
    if provider_name == "gemini":
        return os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
    if provider_name == "ollama":
        # Ollama ignores the key but the OpenAI SDK requires a non-empty string
        return os.getenv("OLLAMA_API_KEY", "ollama")
    if provider_name == "new-api":
        return os.getenv("NEW_API_KEY", "sk-placeholder")
    return os.getenv("ANTHROPIC_API_KEY")


def get_base_url(provider: Optional[str] = None) -> Optional[str]:
    """Base URL for OpenAI-compatible providers; None for native SDKs."""
    provider_name = infer_provider(provider=provider)
    if provider_name == "ollama":
        return os.getenv("OLLAMA_BASE_URL", "http://localhost:11434/v1")
    if provider_name == "new-api":
        return os.getenv("NEW_API_BASE_URL", "http://localhost:3000/v1")
    if provider_name == "gemini":
        return "https://generativelanguage.googleapis.com/v1beta/openai/"
    return None


def generate_text(
    prompt: str = "",
    *,
    system: Optional[str] = None,
    messages: Optional[list[dict[str, Any]]] = None,
    model: Optional[str] = None,
    provider: Optional[str] = None,
    max_tokens: int = 1024,
    temperature: float = 0.0,
) -> str:
    """Generate text and always return a plain string.

    For tool-calling loops (support agent), use the provider SDKs directly
    rather than this function, since tool use requires managing multi-turn
    response objects.
    """
    provider_name = infer_provider(model_name=model, provider=provider)
    selected_model = resolve_model(model=model, provider=provider_name)

    # ── Anthropic ────────────────────────────────────────────────────────────
    if provider_name == "anthropic":
        try:
            import anthropic
        except ImportError as exc:
            raise RuntimeError("pip install anthropic") from exc

        client = anthropic.Anthropic(api_key=get_api_key(provider_name))
        payload_messages = messages or [{"role": "user", "content": prompt}]
        response = client.messages.create(
            model=selected_model,
            max_tokens=max_tokens,
            system=system,
            messages=payload_messages,
        )
        if getattr(response, "content", None):
            first_block = response.content[0]
            return getattr(first_block, "text", str(first_block))
        return ""

    # ── OpenAI-compatible: openai / ollama / new-api ─────────────────────────
    if provider_name in ("openai", "ollama", "new-api"):
        try:
            from openai import OpenAI
        except ImportError as exc:
            raise RuntimeError("pip install openai") from exc

        client = OpenAI(
            api_key=get_api_key(provider_name),
            base_url=get_base_url(provider_name),
        )
        payload: list[dict[str, Any]] = []
        if system:
            payload.append({"role": "system", "content": system})
        payload.extend(messages or [{"role": "user", "content": prompt}])
        response = client.chat.completions.create(
            model=selected_model,
            messages=payload,
            max_tokens=max_tokens,
            temperature=temperature,
        )
        return response.choices[0].message.content or ""

    # ── Gemini (native SDK; free tier at aistudio.google.com) ────────────────
    if provider_name == "gemini":
        try:
            import google.generativeai as genai
        except ImportError as exc:
            raise RuntimeError("pip install google-generativeai") from exc

        api_key = get_api_key(provider_name)
        if not api_key:
            raise RuntimeError("Missing GEMINI_API_KEY or GOOGLE_API_KEY")

        genai.configure(api_key=api_key)
        model_client = genai.GenerativeModel(model_name=selected_model)

        parts: list[str] = []
        if system:
            parts.append(system)
        if messages:
            for m in messages:
                content = m.get("content", "")
                parts.append(content if isinstance(content, str) else str(content))
        elif prompt:
            parts.append(prompt)

        response = model_client.generate_content("\n\n".join(parts))
        return getattr(response, "text", str(response))

    raise ValueError(f"Unsupported provider: {provider_name}")
