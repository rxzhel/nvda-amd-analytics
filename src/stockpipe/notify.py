"""แจ้งเตือนผ่าน Telegram Bot API (เมธอด sendMessage)"""
from __future__ import annotations

import requests


def send_telegram(token: str | None, chat_id: str | None, text: str) -> bool:
    if not token or not chat_id:
        print("  (ไม่ได้ตั้งค่า TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID จึงข้ามการแจ้งเตือน)")
        return False
    try:
        r = requests.post(f"https://api.telegram.org/bot{token}/sendMessage",
                          json={"chat_id": chat_id, "text": text[:4000],
                                "disable_web_page_preview": True}, timeout=20)
        r.raise_for_status()
        return True
    except Exception as exc:  # noqa: BLE001 การแจ้งเตือนล้มเหลวต้องไม่ทำให้ไปป์ไลน์ล้ม
        print(f"  ส่ง Telegram ไม่สำเร็จ: {type(exc).__name__}")
        return False
