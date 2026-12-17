import logging
import time
from typing import Optional

from core.config import GEMINI_API_KEY, GEMINI_MODEL
from core.llm_audit import estimate_tokens, record_llm_usage

logger = logging.getLogger(__name__)

_FALLBACK_MODELS = ("gemini-3.1-flash-lite", "gemini-3.5-flash-lite")
_RESOLVED_MODEL_CACHE: dict[str, str] = {}


class LLMClient:
    """Small provider adapter. Uses Gemini when configured; otherwise demo mode."""
    def __init__(self):
        self.client = None
        self.model = GEMINI_MODEL
        if GEMINI_API_KEY:
            try:
                from google import genai
                from google.genai import types
                self.client = genai.Client(
                    api_key=GEMINI_API_KEY,
                    http_options=types.HttpOptions(
                        timeout=25000,
                        retry_options=types.HttpRetryOptions(attempts=2),
                    ),
                )
            except Exception as exc:
                raise RuntimeError(f"Could not initialize Gemini client: {exc}") from exc

    @property
    def is_live(self) -> bool:
        return self.client is not None

    def _candidate_models(self) -> list[str]:
        candidates: list[str] = []
        cached = _RESOLVED_MODEL_CACHE.get(self.model)
        if cached:
            candidates.append(cached)
        if self.model not in candidates:
            candidates.append(self.model)
        for model in _FALLBACK_MODELS:
            if model not in candidates:
                candidates.append(model)
        return candidates

    @staticmethod
    def _is_retryable_model_error(exc: Exception) -> bool:
        if isinstance(exc, (TimeoutError, ConnectionError)):
            return True
        code = getattr(exc, "code", None)
        if code in {404, 408, 429, 500, 502, 503, 504}:
            return True
        msg = str(exc).upper()
        return any(
            token in msg
            for token in (
                "500", "502", "503", "504", "404", "408", "429",
                "UNAVAILABLE", "DEADLINE_EXCEEDED", "NOT_FOUND", "TIMEOUT", "TIMED OUT",
                "CONNECTION", "RESET",
            )
        )

    @staticmethod
    def _fast_config():
        try:
            from google.genai import types
            return types.GenerateContentConfig(
                thinking_config=types.ThinkingConfig(thinking_budget=0)
            )
        except Exception:
            return None

    def generate(
        self,
        prompt: str,
        system_instruction: Optional[str] = None,
        *,
        use_case: str = "General LLM Call",
        studio: str = "core",
        query_summary: str = "",
        track_usage: bool = True,
    ) -> str:
        t0 = time.perf_counter()
        full_prompt = prompt
        if system_instruction:
            full_prompt = f"System instructions:\n{system_instruction}\n\nUser request:\n{prompt}"

        if not self.client:
            reply = self._demo_response(prompt)
            if track_usage:
                try:
                    record_llm_usage(
                        use_case=use_case,
                        model=f"{self.model} (demo)",
                        prompt_tokens=estimate_tokens(full_prompt),
                        completion_tokens=estimate_tokens(reply),
                        studio=studio,
                        latency_ms=(time.perf_counter() - t0) * 1000.0,
                        token_source="estimated",
                        status="DEMO",
                        prompt_preview=prompt,
                        query_detail=query_summary or prompt,
                    )
                except Exception:
                    pass
            return reply

        fast_cfg = self._fast_config()
        last_exc: Exception | None = None
        for model_name in self._candidate_models():
            # gemini-3.5-flash-lite rejects thinking_budget=0 with 400 INVALID_ARGUMENT
            config = None if "3.5" in model_name else fast_cfg
            try:
                kwargs = {"model": model_name, "contents": full_prompt}
                if config is not None:
                    kwargs["config"] = config
                try:
                    response = self.client.models.generate_content(**kwargs)
                except TypeError:
                    response = self.client.models.generate_content(
                        model=model_name,
                        contents=full_prompt,
                    )
                except Exception as inner_exc:
                    if config is not None and (
                        getattr(inner_exc, "code", None) == 400
                        or "INVALID_ARGUMENT" in str(inner_exc).upper()
                    ):
                        response = self.client.models.generate_content(
                            model=model_name,
                            contents=full_prompt,
                        )
                    else:
                        raise
                _RESOLVED_MODEL_CACHE[GEMINI_MODEL] = model_name
                self.model = model_name
                reply_text = response.text or "The model returned an empty response."

                if track_usage:
                    usage = getattr(response, "usage_metadata", None)
                    p_tok = int(getattr(usage, "prompt_token_count", 0) or 0) if usage is not None else 0
                    c_tok = int(getattr(usage, "candidates_token_count", 0) or 0) if usage is not None else 0
                    th_tok = int(getattr(usage, "thoughts_token_count", 0) or 0) if usage is not None else 0
                    t_tok = int(getattr(usage, "total_token_count", 0) or 0) if usage is not None else 0
                    if usage is not None and (p_tok > 0 or c_tok > 0 or t_tok > 0):
                        tok_src = "usage_metadata"
                        if t_tok <= 0:
                            t_tok = p_tok + c_tok + th_tok
                    else:
                        tok_src = "estimated"
                        p_tok = estimate_tokens(full_prompt)
                        c_tok = estimate_tokens(reply_text)
                        t_tok = p_tok + c_tok
                    try:
                        record_llm_usage(
                            use_case=use_case,
                            model=model_name,
                            prompt_tokens=p_tok,
                            completion_tokens=c_tok,
                            total_tokens=t_tok,
                            studio=studio,
                            latency_ms=(time.perf_counter() - t0) * 1000.0,
                            token_source=tok_src,
                            status="LIVE",
                            prompt_preview=prompt,
                            query_detail=query_summary or prompt,
                        )
                    except Exception:
                        pass

                return reply_text
            except Exception as exc:
                last_exc = exc
                logger.warning("LLM call failed on model %s (%s): %s", model_name, use_case, exc)
                if not self._is_retryable_model_error(exc):
                    break

        if track_usage and last_exc is not None:
            try:
                est_p = estimate_tokens(full_prompt)
                record_llm_usage(
                    use_case=use_case,
                    model=self.model,
                    prompt_tokens=est_p,
                    completion_tokens=0,
                    total_tokens=est_p,
                    studio=studio,
                    latency_ms=(time.perf_counter() - t0) * 1000.0,
                    token_source="estimated",
                    status="ERROR",
                    prompt_preview=prompt,
                    query_detail=f"[ERROR: {type(last_exc).__name__}] {query_summary or prompt}",
                )
            except Exception:
                pass
        raise last_exc  # type: ignore[misc]

    @staticmethod
    def _demo_response(prompt: str) -> str:
        excerpt = prompt.strip().replace("\n", " ")
        excerpt = excerpt[:700]
        return (
            "DEMO MODE — no Gemini API key is configured.\n\n"
            "This is a local placeholder response, not an AI-generated conclusion. "
            "Configure GEMINI_API_KEY in your .env file to enable model generation.\n\n"
            f"Request preview: {excerpt}"
        )
