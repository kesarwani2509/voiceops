"""All settings in one place, read from environment variables."""

import os
from dataclasses import dataclass, field
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


@dataclass
class Settings:
    gcp_project: str = field(default_factory=lambda: os.getenv("GOOGLE_CLOUD_PROJECT", ""))
    gcp_location: str = field(default_factory=lambda: os.getenv("GOOGLE_CLOUD_LOCATION", "global"))
    gemini_model: str = field(default_factory=lambda: os.getenv("GEMINI_MODEL", "gemini-2.5-flash"))
    db_path: str = field(
        default_factory=lambda: os.getenv("DB_PATH", str(BASE_DIR / "voiceops.db"))
    )
    seed_dir: Path = BASE_DIR / "seed_data"
    static_dir: Path = BASE_DIR / "static"


settings = Settings()
