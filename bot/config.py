from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import URL

ROOT_DIR = Path(__file__).resolve().parents[1]

# Loaded in order; later files win on key conflicts.
# Process environment variables (including systemd EnvironmentFile=) override all files.
ENV_FILES: tuple[Path, ...] = (
    ROOT_DIR.parent / ".env.shared",
    ROOT_DIR / ".env.shared",
    ROOT_DIR / ".env",
    ROOT_DIR / ".env.local",
)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=ENV_FILES,
        env_file_encoding="utf-8",
        extra="ignore",
    )

    bot_token: str
    # http://user:pass@host:port or socks5://... (socks needs aiohttp-socks)
    telegram_proxy: str = ""

    mysql_host: str = "127.0.0.1"
    mysql_port: int = 3306
    mysql_user: str = "root"
    mysql_password: str = ""
    mysql_database: str = "marsel3w_bot_eng"

    # llama-server (OpenAI-compatible API)
    llm_enabled: bool = True
    llm_base_url: str = "http://127.0.0.1:8081/v1"
    llm_model: str = ""
    llm_api_key: str = ""
    llm_timeout_sec: int = 60

    # which model profile (local or LLM_PROFILE_<NAME>_*) to use for each user tier
    llm_admin_profile: str = "local"
    llm_vip_profile: str = "local"
    llm_user_profile: str = "local"
    # service requests (character pick, dialog topics, scene plan); empty = user-tier profile
    llm_service_profile: str = "local"
    # if the service profile fails — retry via this one; empty = no retry
    llm_fallback_profile: str = ""
    # on tier-model failure, lines/sentences go to LLM_FALLBACK_PROFILE (default off:
    # the tier model finishes its own work via retries)
    llm_content_fallback: bool = False
    # retries on 429 / 5xx / network drop (cloud models — also on timeout)
    llm_retries: int = 3

    # Machine translation. The LLM writes English only; every gloss and phrase translation goes here.
    # DeepL API key (free keys end with ":fx"); empty = DeepL disabled
    deepl_api_key: str = ""
    # custom endpoint (proxy); empty = picked by the SDK from the key type
    deepl_server_url: str = ""
    deepl_timeout_sec: float = 10.0
    # MyMemory when DeepL is unavailable, out of quota or rejects a language
    mymemory_fallback: bool = True

    # dictionaryapi.dev (IPA transcription)
    online_lookup_enabled: bool = True

    # Default British Neural; per-user gender maps to en-GB Sonia / Ryan
    tts_voice: str = "en-GB-SoniaNeural"
    # Shared TTS assets: en/{voice_id}/word|sentence|combo/{hash}.mp3
    assets_audio_dir: str = str(ROOT_DIR / "assets" / "audio")
    # Pause between word and sentence inside combo clips (ms)
    tts_pause_ms: int = 600
    # Legacy flat cache dir (unused by cards; kept for env compatibility)
    audio_cache_dir: str = str(ROOT_DIR / "audio_cache")

    key_attempts_limit: int = 5
    key_attempts_window_sec: int = 600

    @property
    def database_url(self) -> URL:
        return URL.create(
            drivername="mysql+aiomysql",
            username=self.mysql_user,
            password=self.mysql_password,
            host=self.mysql_host,
            port=self.mysql_port,
            database=self.mysql_database,
            query={"charset": "utf8mb4"},
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()
