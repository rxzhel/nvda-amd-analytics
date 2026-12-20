"""ค่าตั้งค่าทั้งหมดของไปป์ไลน์ อ่านจาก Environment Variables (GitHub Secrets) ไม่เขียนรหัสผ่านไว้ในโค้ด"""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BACKUP_DIR = ROOT / "data" / "backup"

HISTORY_YEARS = 5          # ข้อมูลย้อนหลัง 5 ปี (หัวข้อ 6.1)
OVERLAP_DAYS = 10          # ดึงซ้อนย้อนหลังเพื่อตรวจว่า Adjusted Close ถูกปรับย้อนหลังหรือไม่
ADJ_TOLERANCE = 1e-4       # ส่วนต่างสัมพัทธ์ที่ถือว่าเกิดการแตกพาร์/ปันผล
ABNORMAL_MOVE = 0.40       # ราคาเปลี่ยน > 40% ในวันเดียว = ผิดปกติ (เตือน ไม่ลบ)
MAX_RETRIES = 3            # ลองดึงใหม่สูงสุด 3 ครั้ง (หัวข้อ 6.4)
RETRY_BASE_SECONDS = 5
TRADING_DAYS = 252


def _flag(name: str, default: str = "false") -> bool:
    return os.getenv(name, default).strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    database_url: str
    telegram_token: str | None
    telegram_chat_id: str | None
    mode: str                    # daily | backfill
    backfill_start: str | None   # YYYY-MM-DD
    simulate_api_failure: bool
    notify_every_run: bool
    trigger_type: str
    github_run_id: str | None

    @classmethod
    def from_env(cls) -> "Settings":
        url = os.getenv("DATABASE_URL", "").strip()
        if not url:
            raise RuntimeError("ไม่พบ DATABASE_URL (ตั้งค่าใน GitHub Secrets หรือไฟล์ .env)")
        event = os.getenv("GITHUB_EVENT_NAME", "local")
        return cls(
            database_url=url,
            telegram_token=os.getenv("TELEGRAM_BOT_TOKEN") or None,
            telegram_chat_id=os.getenv("TELEGRAM_CHAT_ID") or None,
            mode=(os.getenv("PIPELINE_MODE") or "daily").strip().lower(),
            backfill_start=(os.getenv("BACKFILL_START") or "").strip() or None,
            simulate_api_failure=_flag("SIMULATE_API_FAILURE"),
            notify_every_run=_flag("NOTIFY_EVERY_RUN", "true"),
            trigger_type=event if event in {"schedule", "workflow_dispatch"} else "local",
            github_run_id=os.getenv("GITHUB_RUN_ID"),
        )
