import litellm

from app.core.errors import AppError

DEFAULT_MODELS = {
    "openai": "gpt-4o-mini",
    "anthropic": "claude-haiku-5-5",
    "google_ai": "gemini-2.5-flash",
    "openrouter": "openai/gpt-4o-mini",
    "groq": "llama-3.1-8b-instant",
}
LITELLM_PREFIX = {"google_ai": "gemini", "openai_compatible": "openai"}


async def complete(
    provider: str, secret: str, config: dict, messages: list[dict], max_tokens: int
) -> str:
    model = config.get("model") or DEFAULT_MODELS.get(provider)
    if not model:
        raise AppError("llm_model_required", "Set a model name for this provider.")
    try:
        response = await litellm.acompletion(
            model=f"{LITELLM_PREFIX.get(provider, provider)}/{model}",
            api_key=secret,
            api_base=config.get("base_url"),
            messages=messages,
            max_tokens=max_tokens,
            timeout=30,
        )
    except litellm.AuthenticationError:
        raise AppError("llm_auth_failed", "The AI provider rejected this key.", 502) from None
    except litellm.RateLimitError:
        raise AppError(
            "llm_rate_limited", "The AI provider says there are too many requests.", 429
        ) from None
    except Exception:  # noqa: BLE001  (any other provider failure)
        raise AppError("llm_unavailable", "Couldn't reach the AI provider.", 502) from None
    return response.choices[0].message.content or ""
