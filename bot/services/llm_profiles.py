"""LLM profiles and profile selection by user tier (admin / vip / user).

The `local` profile always exists and is built from LLM_BASE_URL / LLM_MODEL / LLM_API_KEY / LLM_TIMEOUT_SEC.
Others are defined in .env via LLM_PROFILE_<NAME>_<FIELD>, where NAME is letters and digits without "_":

    LLM_PROFILE_GEMINI_KIND=gemini
    LLM_PROFILE_GEMINI_BASE_URL=https://generativelanguage.googleapis.com/v1beta/openai
    LLM_PROFILE_GEMINI_MODEL=gemini-2.5-flash
    LLM_PROFILE_GEMINI_API_KEY=...
"""

from __future__ import annotations

import json
import logging
import os
import re
from collections import defaultdict
from contextvars import ContextVar
from dataclasses import dataclass, field
from functools import lru_cache

from dotenv import dotenv_values

from bot.config import ENV_FILES, get_settings

logger = logging.getLogger(__name__)

# llamacpp — llama-server: supports repeat_penalty and other extensions
# openai   — any OpenAI-compatible cloud API (OpenAI, OpenRouter, Groq, DeepSeek...)
# gemini   — Google OpenAI-compatible endpoint: no penalty params, thinking disabled
KINDS = ("llamacpp", "openai", "gemini")
TIERS = ("admin", "vip", "user")

_FIELD_RE = re.compile(r"^LLM_PROFILE_([A-Z0-9]+)_(KIND|BASE_URL|MODEL|API_KEY|TIMEOUT_SEC|EXTRA|LABEL)$")
_GEMINI_DEFAULT_EXTRA = {"reasoning_effort": "none"}

_current_tier: ContextVar[str] = ContextVar("llm_tier", default="user")


@dataclass(frozen=True)
class LLMProfile:
    name: str
    kind: str
    base_url: str
    model: str = ""
    api_key: str = ""
    timeout_sec: int = 60
    # arbitrary fields merged into the request body (JSON object)
    extra: dict = field(default_factory=dict)
    # short display name for the user (Gemini, Qwen); empty = derived from model name
    label: str = ""

    @property
    def display_name(self) -> str:
        if self.label:
            return self.label
        family = re.match(r"[A-Za-z]*", self.model.rsplit("/", 1)[-1]).group(0)
        return (family or self.name).capitalize()


def _parse_extra(name: str, raw: str) -> dict:
    try:
        value = json.loads(raw)
    except json.JSONDecodeError:
        logger.warning("LLM_PROFILE_%s_EXTRA is not valid JSON, ignored", name.upper())
        return {}
    return value if isinstance(value, dict) else {}


@lru_cache
def load_profiles() -> dict[str, LLMProfile]:
    settings = get_settings()
    profiles = {
        "local": LLMProfile(
            name="local",
            kind="llamacpp",
            base_url=settings.llm_base_url,
            model=settings.llm_model,
            api_key=settings.llm_api_key,
            timeout_sec=settings.llm_timeout_sec,
        )
    }

    env: dict[str, str | None] = {}
    for path in ENV_FILES:
        if path.is_file():
            env.update(dotenv_values(path))
    env.update(os.environ)
    raw: dict[str, dict[str, str]] = defaultdict(dict)
    for key, value in env.items():
        match = _FIELD_RE.match(key.upper())
        if match and value is not None:
            raw[match.group(1).lower()][match.group(2)] = value.strip()

    for name, fields in raw.items():
        base = profiles.get(name)
        kind = (fields.get("KIND") or (base.kind if base else "openai")).lower()
        if kind not in KINDS:
            logger.warning("LLM profile %r: unknown KIND=%r, expected one of %s", name, kind, KINDS)
            continue
        base_url = fields.get("BASE_URL") or (base.base_url if base else "")
        if not base_url:
            logger.warning("LLM profile %r: BASE_URL is empty, skipped", name)
            continue
        extra = dict(_GEMINI_DEFAULT_EXTRA) if kind == "gemini" else {}
        if "EXTRA" in fields:
            extra.update(_parse_extra(name, fields["EXTRA"]))
        profiles[name] = LLMProfile(
            name=name,
            kind=kind,
            base_url=base_url,
            model=fields.get("MODEL", base.model if base else ""),
            api_key=fields.get("API_KEY", base.api_key if base else ""),
            timeout_sec=int(fields.get("TIMEOUT_SEC") or (base.timeout_sec if base else settings.llm_timeout_sec)),
            extra=extra,
            label=fields.get("LABEL", base.label if base else ""),
        )
    return profiles


def tier_for_user_type(user_type: str | None) -> str:
    if user_type == "admin":
        return "admin"
    if user_type == "vip":
        return "vip"
    return "user"


def set_current_tier(user_type: str | None) -> None:
    _current_tier.set(tier_for_user_type(user_type))


def current_tier() -> str:
    return _current_tier.get()


def _profile_name_for_tier(tier: str) -> str:
    settings = get_settings()
    return {
        "admin": settings.llm_admin_profile,
        "vip": settings.llm_vip_profile,
        "user": settings.llm_user_profile,
    }.get(tier, settings.llm_user_profile).strip().lower()


def profiles_for_task(task: str, tier: str | None = None) -> list[LLMProfile]:
    """content — lines, sentences: user-tier model (fallback only if LLM_CONTENT_FALLBACK).
    service — character, topics, scene, word meaning: LLM_SERVICE_PROFILE, then LLM_FALLBACK_PROFILE."""
    settings = get_settings()
    tier_name = _profile_name_for_tier(tier or current_tier())
    fallback = settings.llm_fallback_profile.strip().lower()
    if task == "service":
        names = [settings.llm_service_profile.strip().lower() or tier_name, fallback]
    else:
        names = [tier_name, fallback if settings.llm_content_fallback else ""]
    return _resolve(names)


def uses_cloud_for_content(tier: str | None = None) -> bool:
    chain = profiles_for_task("content", tier)
    return bool(chain) and chain[0].kind != "llamacpp"


def _resolve(names: list[str]) -> list[LLMProfile]:
    profiles = load_profiles()
    chain: list[LLMProfile] = []
    for name in names:
        if not name or any(p.name == name for p in chain):
            continue
        profile = profiles.get(name)
        if profile is None:
            logger.warning("LLM profile %r is not defined in .env", name)
            continue
        chain.append(profile)
    return chain


def model_label_for_user_type(user_type: str | None) -> str | None:
    """Short display name of the user's primary model; None if AI is off or the profile is unset."""
    if not get_settings().llm_enabled:
        return None
    profile = load_profiles().get(_profile_name_for_tier(tier_for_user_type(user_type)))
    return profile.display_name if profile else None


def describe_routing() -> str:
    settings = get_settings()
    parts = [f"{tier}={_profile_name_for_tier(tier)}" for tier in TIERS]
    parts.append(f"service={settings.llm_service_profile.strip().lower() or 'tier'}")
    fallback = settings.llm_fallback_profile.strip().lower()
    if fallback:
        parts.append(f"fallback={fallback}" + ("" if settings.llm_content_fallback else " (service only)"))
    return ", ".join(parts)
