"""Single source of application configuration.

All environment variables are read here and nowhere else. Values come from the
process environment first, then from ONE file: the repo-root `.env` (the same file Docker uses). A leftover
`back-end/.env` is ignored and reported with a warning at start (E0.12).
Required variables have no defaults: the app refuses to start without them.
"""

import logging
import re
from pathlib import Path
from typing import List, Literal

from pydantic import ValidationError, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.core.secret_policy import (  # noqa: F401  (re-exported: tests and callers use config.<name>)
    KNOWN_PUBLIC_SECRET_KEY_SHA256,
    MIN_SECRET_KEY_LENGTH,
    SECRET_KEY_HINT,
    sha256_hex,
)

# back-end/app/core/config.py -> parents[3] is the repository root
_ROOT = Path(__file__).resolve().parents[3]
ENV_FILE = _ROOT / ".env"
# read until E0.12 (it used to override the root .env, which hid a stale key); now ignored with a warning
LEGACY_ENV_FILE = _ROOT / "back-end" / ".env"

logger = logging.getLogger(__name__)

# SECRET_KEY strength (E0.11): the policy and the SHA-256 list of published values live in secret_policy.py


ThinkingMode = Literal["disabled", "between_tools", "default"]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=ENV_FILE,
        env_file_encoding="utf-8",
        extra="ignore",
        str_strip_whitespace=True,
        # a validation error must never print the rejected value (SECRET_KEY, the password in DATABASE_URL)
        hide_input_in_errors=True,
    )

    # --- Required -----------------------------------------------------
    database_url: str  # postgresql+asyncpg://user:pass@host:5432/db
    secret_key: str  # JWT signing key, no fallback

    # --- Database -----------------------------------------------------
    db_echo: bool = False  # log every SQL statement

    # --- Auth / HTTP --------------------------------------------------
    algorithm: str = "HS256"
    frontend_url: str = "http://localhost:5173"

    # --- UA-ID lookup (E1.7a) ------------------------------------------
    # Temporary: ask Clarity Project for a UA-ID that our own table does not know yet. Its licence forbids automatic
    # collection (clause 3.10), so it is OFF by default and in production; local and staging may turn it on until the
    # index of E1.7b exists (which removes it). One question per second at most, every answer is stored.
    ua_id_external_lookup: bool = False

    # --- Risk (E1.10) -------------------------------------------------
    # Minimum share (by tender cost) of the priced items that must have a market estimate for the aggregate verdict.
    aggregate_min_coverage: float = 0.6
    # Minimum number of market prices under a per-item deviation for it to score (E1.13; the threshold of E4.6).
    price_min_observations: int = 3
    # Comparability guards (E1.16): a tender/market price ratio above this in either direction is treated as a unit
    # mismatch, not a deviation; a coefficient of variation of the market prices above this (the usual homogeneity
    # criterion, 33 %) makes the median unreliable. Such items stay out of the score and say why.
    price_max_ratio: float = 5.0
    price_max_cv: float = 0.33
    # Standard VAT rate: used only to bring an item or budget price WITHOUT VAT to a price with VAT when the contract
    # does not say it (amount / amountNet); the comparison is then marked approximate (E1.8).
    vat_rate: float = 0.20
    # Precision of the documentation analysis (share of true findings among labeled ones) below which findings stay
    # out of the overall score. A documented threshold; switching is manual through doc_findings_in_score.
    doc_findings_min_precision: float = 0.7
    # false: documentation findings are shown apart ("need a check") and add no points to the overall score.
    doc_findings_in_score: bool = False

    # --- LLM providers ------------------------------------------------
    anthropic_api_key: str = ""
    llm_fast_model: str = "claude-haiku-5-5"
    llm_smart_model: str = "claude-sonnet-5-5"
    # Which model analyses documents (item extraction, discriminatory requirements):
    # "fast" (Haiku) or "smart" (Sonnet). Final choice is made on the E5.2 benchmark.
    llm_document_tier: Literal["fast", "smart"] = "fast"
    # Reasoning ("thinking") parameter of each kind of request, set per task and never guessed from the model name.
    # "disabled": Haiku 5.5 (Sonnet 5.5 rejects it with 400); "between_tools": the switch-off value Sonnet 5.5 accepts;
    # "default": send no parameter (Haiku 5.5 then reasons: slower, 3-10x more output tokens for the same answer).
    # With LLM_DOCUMENT_TIER=smart set the extract and documents values to "between_tools".
    llm_thinking_classify: ThinkingMode = "disabled"
    llm_thinking_validate: ThinkingMode = "disabled"
    llm_thinking_extract: ThinkingMode = "disabled"
    llm_thinking_documents: ThinkingMode = "disabled"
    gemini_api_key: str = ""
    gemini_models: str = "gemini-3.5-flash-lite,gemini-3.1-flash-lite,gemini-2.5-flash-lite"
    huggingface_api_key: str = ""

    # --- Cache --------------------------------------------------------
    redis_url: str = ""
    cache_ttl_seconds: int = 7200

    @field_validator("secret_key")
    @classmethod
    def _secret_key_must_be_strong(cls, value: str) -> str:
        """Refuse a short key or a value that is public in the repository history. The messages never contain the value."""
        if len(value) < MIN_SECRET_KEY_LENGTH:
            raise ValueError(f"must be at least {MIN_SECRET_KEY_LENGTH} characters long. {SECRET_KEY_HINT}")
        if sha256_hex(value) in KNOWN_PUBLIC_SECRET_KEY_SHA256:
            raise ValueError(
                "is a placeholder or an old key that is public in the repository history, "
                f"so it protects nothing. Replace it. {SECRET_KEY_HINT}"
            )
        return value

    @property
    def gemini_model_list(self) -> List[str]:
        return [m.strip() for m in self.gemini_models.split(",") if m.strip()]


def warn_if_legacy_env_file(path: Path | None = None) -> bool:
    """Log a warning if the ignored back-end/.env exists. Names of its variables only, never their values.

    Returns True when the warning was logged."""
    path = path or LEGACY_ENV_FILE
    if not path.is_file():
        return False
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        text = ""
    names = sorted({m.group(1) for m in re.finditer(r"^\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=", text, re.M)})
    logger.warning(
        "%s exists but is IGNORED: since E0.12 Settings reads only the repo-root .env (the file Docker uses). "
        "Variables defined in the ignored file (names only): %s. "
        "Move the ones you need to the root .env and delete the file.",
        "back-end/.env", ", ".join(names) or "none",
    )
    return True


def load_settings() -> Settings:
    """Build Settings, turning validation errors into a readable startup error."""
    warn_if_legacy_env_file()
    try:
        return Settings()
    except ValidationError as exc:
        lines = [
            f"  - {'.'.join(str(p) for p in err['loc']).upper()}: {err['msg']}"
            for err in exc.errors()
        ]
        raise RuntimeError(
            "Invalid configuration. Set these environment variables "
            "(or add them to .env, see .env.example):\n" + "\n".join(lines)
        ) from None


settings = load_settings()
