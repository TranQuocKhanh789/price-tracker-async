import httpx

from app.core.config import settings


def send_notification(
    channel: str,
    message: str,
    channel_target: str | None = None,
) -> tuple[bool, str | None]:
    """Trả về (thành_công, thông_điệp_lỗi_nếu_có)."""
    normalized = channel.strip().lower()

    if normalized == "telegram":
        target_chat_id = channel_target or settings.telegram_default_chat_id
        if not settings.telegram_bot_token or not target_chat_id:
            print(f"[TELEGRAM MOCK -> {target_chat_id or 'default'}] {message}")
            return True, None

        url = f"https://api.telegram.org/bot{settings.telegram_bot_token}/sendMessage"
        try:
            with httpx.Client(timeout=10.0) as client:
                resp = client.post(
                    url,
                    json={
                        "chat_id": target_chat_id,
                        "text": message,
                    },
                )
                if resp.status_code == 200:
                    return True, None
                return False, f"Telegram HTTP {resp.status_code}: {resp.text}"
        except httpx.HTTPError as exc:
            return False, f"Lỗi kết nối Telegram: {exc}"

    if normalized in {"console", "webhook", "email"}:
        target_label = channel_target or "default"
        print(f"[{normalized.upper()} -> {target_label}] {message}")
        return True, None

    return False, f"Kênh thông báo không được hỗ trợ: {channel}"