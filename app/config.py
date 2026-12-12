"""All settings in one place, read from environment variables."""

import os
import re
from dataclasses import dataclass, field
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

DEFAULT_GEMINI_MODEL = "gemini-3.5-flash"
MIN_GEMINI_VERSION = (3, 5)  # only Gemini 3.5 and newer are allowed


def check_gemini_model(name: str) -> str:
    """Return the model name if it is Gemini 3.5 or newer, otherwise raise a clear error.

    Accepted examples: gemini-3.5-flash, gemini-3.5-flash-lite, gemini-4.0-flash.
    Rejected examples: gemini-2.5-flash, gemini-3.1-flash-lite, gemini-flash-latest.
    """
    match = re.fullmatch(r"gemini-(\d+)\.(\d+)-[a-z0-9.-]+", name.strip())
    if not match or (int(match[1]), int(match[2])) < MIN_GEMINI_VERSION:
        raise ValueError(
            f"GEMINI_MODEL='{name}' is not allowed. Use Gemini 3.5 or newer, "
            f"e.g. '{DEFAULT_GEMINI_MODEL}'."
        )
    return name.strip()


@dataclass
class Settings:
    gemini_api_key: str = field(default_factory=lambda: os.getenv("GEMINI_API_KEY", ""))
    gemini_model: str = field(
        default_factory=lambda: os.getenv("GEMINI_MODEL", "") or DEFAULT_GEMINI_MODEL
    )
    # Comma-separated backups used when the main model hits its quota (429).
    gemini_fallback_models: str = field(
        default_factory=lambda: os.getenv("GEMINI_FALLBACK_MODELS", DEFAULT_GEMINI_MODEL)
    )
    db_path: str = field(
        default_factory=lambda: os.getenv("DB_PATH", str(BASE_DIR / "voiceops.db"))
    )
    seed_dir: Path = BASE_DIR / "seed_data"
    static_dir: Path = BASE_DIR / "static"

    def __post_init__(self) -> None:
        # Fail at startup, not in the middle of a technician's voice update.
        self.gemini_model = check_gemini_model(self.gemini_model)
        for name in self.gemini_fallback_models.split(","):
            if name.strip():
                check_gemini_model(name)

    def model_chain(self) -> list[str]:
        """Main model first, then the fallbacks, without duplicates."""
        names = [self.gemini_model, *self.gemini_fallback_models.split(",")]
        chain: list[str] = []
        for name in (n.strip() for n in names):
            if name and name not in chain:
                chain.append(name)
        return chain


settings = Settings()
