"""組合每日推播訊息並送到 Telegram。

執行：
  python scripts/notify.py                  立即推播
  python scripts/notify.py --wait-until 12:05  等到台北時間 12:05 再推（已超過就立即推）
  python scripts/notify.py --dry-run        只印出訊息，不送出

需要的環境變數（放在 GitHub repo secrets）：
  TELEGRAM_BOT_TOKEN  BotFather 給的 Token
  TELEGRAM_CHAT_ID    你的 Chat ID
  SITE_URL            網站網址（選填，預設由 GITHUB_REPOSITORY 推算）
"""
from __future__ import annotations

import argparse
import html
import json
import os
import sys
import time
from datetime import date, datetime, timedelta
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import CATEGORIES, TPE, fmt_md  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
SITE_DATA = ROOT / "site" / "data"
STATE_FILE = ROOT / "data" / "state.json"  # last_notified：最後成功推播的日期

TELEGRAM_LIMIT = 4096   # Telegram 單則訊息字數上限
MAX_NEW = 15            # 「今日新增」最多列幾筆
MAX_WEEKEND = 5         # 「本週末」最多列幾筆
WEEKDAYS = "一二三四五六日"


def site_url() -> str:
    """網站網址：優先用 SITE_URL，否則依 GitHub repo 名稱推算 Pages 網址。"""
    if os.environ.get("SITE_URL"):
        return os.environ["SITE_URL"].rstrip("/") + "/"
    repo = os.environ.get("GITHUB_REPOSITORY", "WendelinXin/taipei-events")
    owner, name = repo.split("/", 1)
    return f"https://{owner.lower()}.github.io/{name}/"


def esc(text: str) -> str:
    """Telegram HTML 模式需要跳脫 < > &。"""
    return html.escape(text or "", quote=False)


def event_line(ev: dict, base_url: str) -> str:
    """一筆活動的推播文字：・【類別】標題（日期），標題連到本站該活動。"""
    cat = ev["categories"][0] if ev["categories"] else "活動"
    period = fmt_md(ev["start"])
    if ev.get("end") and ev["end"] != ev["start"]:
        period += f"–{fmt_md(ev['end'])}"
    link = f"{base_url}#e={requests.utils.quote(ev['id'], safe='')}"
    area = f" {ev['district']}" if ev.get("district") else ""
    return f"・【{cat}】<a href=\"{esc(link)}\">{esc(ev['title'])}</a>（{period}{area}）"


def upcoming_weekend(today: date) -> tuple[date, date]:
    """本週末的週六與週日；今天若是週六或週日就是今天所在的週末。"""
    if today.weekday() == 6:  # 週日
        return today - timedelta(days=1), today
    sat = today + timedelta(days=(5 - today.weekday()) % 7)
    return sat, sat + timedelta(days=1)


def overlaps(ev: dict, start: date, end: date) -> bool:
    """活動期間是否與 [start, end] 有重疊。"""
    s = date.fromisoformat(ev["start"])
    e = date.fromisoformat(ev.get("end") or ev["start"])
    return s <= end and e >= start


def build_message(data: dict, meta: dict, base_url: str) -> str:
    """組出推播訊息，必要時刪減「今日新增」列表以符合 4096 字上限。"""
    today = date.fromisoformat(data["date"])
    events = data["events"]
    month_end = today + timedelta(days=30)

    new_events = [e for e in events if e.get("is_new")]
    month_events = [e for e in events if overlaps(e, today, month_end)]
    sat, sun = upcoming_weekend(today)
    # 本週末：優先挑短期活動（長期展覽天天都在，不算「週末限定」），音樂表演排後面
    weekend = sorted(
        (e for e in events if overlaps(e, sat, sun)),
        key=lambda e: (e["categories"] == ["音樂表演"],
                       (date.fromisoformat(e["end"]) - date.fromisoformat(e["start"])).days,
                       e["start"]),
    )[:MAX_WEEKEND]

    # 各類別數量（一筆可屬多類，所以總和可能大於總數）
    counts = {c: sum(c in e["categories"] for e in month_events) for c in CATEGORIES}
    count_text = "｜".join(f"{c} {n}" for c, n in counts.items() if n)

    def render(new_limit: int) -> str:
        lines = [f"📅 <b>雙北活動日報 {today.month}/{today.day}（{WEEKDAYS[today.weekday()]}）</b>", ""]
        if data.get("baseline"):
            lines.append("🆕 今天第一次建立資料，明天起會列出每日新增活動。")
        else:
            lines.append(f"🆕 <b>今日新增 {len(new_events)} 筆</b>")
            lines += [event_line(e, base_url) for e in new_events[:new_limit]]
            if len(new_events) > new_limit:
                lines.append(f"…還有 {len(new_events) - new_limit} 筆，請看網站")
        lines += ["", f"📆 <b>未來一個月 {len(month_events)} 筆</b>", count_text or "（無）"]
        if weekend:
            lines += ["", f"⭐ <b>本週末 {sat.month}/{sat.day}–{sun.month}/{sun.day}</b>"]
            lines += [event_line(e, base_url) for e in weekend]
        # 有來源抓取失敗時附註，方便知道資料可能不完整
        failed = [s["name"] for s in meta.get("sources", {}).values() if not s.get("ok")]
        if failed:
            lines += ["", f"⚠️ 今日抓取失敗（沿用前一天資料）：{'、'.join(failed)}"]
        lines += ["", f"👉 <a href=\"{esc(base_url)}\">完整清單</a>"]
        return "\n".join(lines)

    # 從 MAX_NEW 開始逐步減少列出筆數，直到字數符合上限
    for limit in range(MAX_NEW, -1, -1):
        text = render(limit)
        if len(text) <= TELEGRAM_LIMIT:
            return text
    return text[:TELEGRAM_LIMIT]


def wait_until(hhmm: str) -> None:
    """睡到台北時間 hhmm；若已經超過就直接返回。"""
    hour, minute = map(int, hhmm.split(":"))
    now = datetime.now(TPE)
    target = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    seconds = (target - now).total_seconds()
    if seconds > 0:
        print(f"等待 {int(seconds)} 秒，到台北時間 {hhmm} 推播")
        time.sleep(seconds)
    else:
        print(f"已超過 {hhmm}（排程延遲），立即推播")


def send_telegram(text: str) -> None:
    """呼叫 Telegram Bot API 發送訊息。"""
    token = os.environ["TELEGRAM_BOT_TOKEN"]
    chat_id = os.environ["TELEGRAM_CHAT_ID"]
    resp = requests.post(
        f"https://api.telegram.org/bot{token}/sendMessage",
        data={"chat_id": chat_id, "text": text, "parse_mode": "HTML",
              "disable_web_page_preview": "true"},
        timeout=30,
    )
    if not resp.ok:
        # 不印出 URL，避免 Token 出現在 log
        raise RuntimeError(f"Telegram 回應 {resp.status_code}：{resp.text[:300]}")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--wait-until", help="等到台北時間 HH:MM 再推播")
    parser.add_argument("--dry-run", action="store_true", help="只印出訊息")
    parser.add_argument("--once", action="store_true",
                        help="今天已推播過就略過（排程用：一天有多個備援排程，只推第一次）")
    parser.add_argument("--check", action="store_true",
                        help="只檢查今天是否已推播：已推播輸出 sent，否則 pending")
    args = parser.parse_args()

    state = json.loads(STATE_FILE.read_text(encoding="utf-8")) if STATE_FILE.exists() else {}
    today = datetime.now(TPE).date().isoformat()
    already = state.get("last_notified") == today
    if args.check:
        print("sent" if already else "pending")
        return 0
    if args.once and already:
        print(f"今天（{today}）已推播過，略過")
        return 0

    data = json.loads((SITE_DATA / "events.json").read_text(encoding="utf-8"))
    meta = json.loads((SITE_DATA / "meta.json").read_text(encoding="utf-8"))
    text = build_message(data, meta, site_url())

    if args.dry_run:
        print(text)
        print(f"\n（{len(text)} 字）")
        return 0
    # 還沒設定 Telegram secrets 時只提醒、不讓整個流程失敗
    if not os.environ.get("TELEGRAM_BOT_TOKEN") or not os.environ.get("TELEGRAM_CHAT_ID"):
        print("⚠️ 尚未設定 TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID，略過推播。訊息內容如下：\n")
        print(text)
        return 0
    if args.wait_until:
        wait_until(args.wait_until)
    send_telegram(text)
    # 記錄今天已推播，讓後面的備援排程不會重複推
    state["last_notified"] = today
    STATE_FILE.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")
    print("推播完成")
    return 0


if __name__ == "__main__":
    sys.exit(main())
