"""Load sites and assets from seed_data/sites_assets.json.

Run directly with:  uv run python -m app.seed
"""

import json
from datetime import date, timedelta

from app.config import settings
from app.db import get_conn, init_db


def _days_from_today(days: int | None) -> str | None:
    if days is None:
        return None
    return (date.today() + timedelta(days=days)).isoformat()


def seed() -> None:
    data = json.loads((settings.seed_dir / "sites_assets.json").read_text(encoding="utf-8"))
    init_db()
    with get_conn() as conn:
        for s in data["sites"]:
            conn.execute(
                "INSERT OR REPLACE INTO sites VALUES (?, ?, ?, ?, ?, ?)",
                (
                    s["site_id"],
                    s["name"],
                    s["city"],
                    json.dumps(s["aliases"]),
                    s["amc_tier"],
                    _days_from_today(s.get("amc_days_left")),
                ),
            )
        for a in data["assets"]:
            conn.execute(
                "INSERT OR REPLACE INTO assets VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    a["asset_id"],
                    a["site_id"],
                    a["label"],
                    a["asset_type"],
                    a["model"],
                    a["serial_no"],
                    json.dumps(a["aliases"]),
                    _days_from_today(-a["installed_days_ago"]),
                    _days_from_today(a["warranty_days_left"]),
                ),
            )


if __name__ == "__main__":
    seed()
    print(f"Seeded {settings.db_path}")
