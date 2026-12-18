"""每日資料建置：抓取所有來源 → 整併去重 → 判定新增 → 輸出網站資料。

執行：python scripts/build.py
輸出：
  site/data/events.json       網站與推播使用的活動清單
  site/data/attractions.json  景點清單
  site/data/meta.json         產生時間與各來源抓取狀態
  data/seen.json              每個活動 id 第一次出現的日期（判定「今日新增」用）
"""
from __future__ import annotations

import json
import sys
import traceback
from datetime import datetime
from difflib import SequenceMatcher
from pathlib import Path

# 讓 scripts/ 底下的模組可以直接 import
sys.path.insert(0, str(Path(__file__).resolve().parent))

from common import CATEGORIES, TPE, add_days, is_not_event, normalize_title, today_tpe  # noqa: E402
from sources import culture, ntpc, taipei_travel, taipei_zoo  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
SITE_DATA = ROOT / "site" / "data"
SEEN_FILE = ROOT / "data" / "seen.json"
STATE_FILE = ROOT / "data" / "state.json"  # 記錄基準日與最後推播日

# 活動來源：(代號, 顯示名稱, 抓取函式)。
# 順序也是去重時的優先順序：排前面的來源保留為主資料。
EVENT_SOURCES = [
    ("tp-travel", "臺北旅遊網", taipei_travel.events),
    ("tp-zoo", "臺北市立動物園", taipei_zoo.events),
    ("ntpc-culture", "新北市文化局", ntpc.culture_events),
    ("ntpc-recent", "新北市政府近期活動", ntpc.recent_events),
    ("ntpc-hakka", "新北市客家事務局", ntpc.hakka_events),
    ("culture", "文化部藝文資訊平台", culture.events),
]
ATTRACTION_SOURCES = [
    ("tp-attr", "臺北旅遊網景點", taipei_travel.attractions),
    ("ntpc-attr", "新北市觀光旅遊景點", ntpc.attractions),
]

SEEN_KEEP_DAYS = 400
DROP_RATIO = 0.5          # 這次筆數低於上次的這個比例就視為異常
DROP_MIN_PREVIOUS = 20    # 上次筆數太少時不檢查（小來源自然波動大）  # seen.json 只保留這麼多天內的紀錄，避免檔案無限長大


def load_json(path: Path, default):
    """讀 JSON 檔，不存在或壞掉時回傳預設值。"""
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def write_json(path: Path, data, *, pretty: bool = False) -> None:
    """寫 JSON 檔（中文不轉義）。網站資料用精簡格式以減少下載量。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(data, ensure_ascii=False, indent=1 if pretty else None,
                      separators=None if pretty else (",", ":"))
    path.write_text(text, encoding="utf-8")


def run_sources(sources, previous: list[dict], key_field: str):
    """執行每個來源；某個來源失敗時沿用上一次的資料，並記錄失敗原因。

    key_field：用來把上一次的資料對回來源（活動用 source，景點用 id 前綴）。
    """
    items: list[dict] = []
    status: dict[str, dict] = {}
    for key, name, func in sources:
        old = [x for x in previous if _source_key(x, key_field) == key]
        try:
            got = func()
            # 問題點：來源 API 偶爾「成功」回應卻只給部分資料（12/18 文化部從 330 筆掉到 35 筆）。
            # 筆數比上次少一半以上時視為異常，沿用上次資料，並在推播註明。
            if len(old) >= DROP_MIN_PREVIOUS and len(got) < len(old) * DROP_RATIO:
                raise RuntimeError(f"筆數驟降：上次 {len(old)} 筆，這次只有 {len(got)} 筆")
            items.extend(got)
            status[key] = {"name": name, "ok": True, "count": len(got)}
            print(f"[OK]   {name}: {len(got)} 筆")
        except Exception as err:  # 任何錯誤都不中斷整體流程
            traceback.print_exc()
            items.extend(old)
            status[key] = {"name": name, "ok": False, "count": len(old),
                           "error": str(err)[:300]}
            print(f"[FAIL] {name}: {err}（沿用上次 {len(old)} 筆）")
    return items, status


def _source_key(item: dict, key_field: str) -> str:
    """取出項目所屬的來源代號。"""
    if key_field == "source":
        # 合併過的活動可能來自多個來源，只要 member_ids 含該來源就算
        return item.get("source", "")
    prefix = item["id"].split(":", 1)[0]
    return {"tp": "tp-attr", "ntpc": "ntpc-attr"}.get(prefix, prefix)


# ---------------------------------------------------------------- 去重

def is_same_event(a: dict, b: dict) -> bool:
    """判斷兩筆活動是否為同一活動：同城市、同開始日、標題相似。"""
    if a["start"] != b["start"] or (a["city"] and b["city"] and a["city"] != b["city"]):
        return False
    ta, tb = normalize_title(a["title"]), normalize_title(b["title"])
    if not ta or not tb:
        return False
    # 一個標題完整包含另一個（且不是太短的字）也視為相同，例如加了主辦單位前綴
    if min(len(ta), len(tb)) >= 6 and (ta in tb or tb in ta):
        return True
    return SequenceMatcher(None, ta, tb).ratio() >= 0.9


def merge_into(main: dict, other: dict) -> None:
    """把 other 合併進 main：補空欄位、聯集類別、累積來源。"""
    for field in ("district", "venue", "address", "time", "price", "image", "lat", "lng", "city"):
        if not main.get(field) and other.get(field):
            main[field] = other[field]
    # 說明取比較完整（較長）的那份，摘要跟著換
    if len(other.get("description", "")) > len(main.get("description", "")):
        main["description"] = other["description"]
        main["summary"] = other["summary"] or main["summary"]
    # 結束日取較晚者，避免活動被提早下架
    if other.get("end") and (not main.get("end") or other["end"] > main["end"]):
        main["end"] = other["end"]
    cats = set(main["categories"]) | set(other["categories"])
    if len(cats) > 1:
        cats.discard("其他活動")
    main["categories"] = [c for c in CATEGORIES if c in cats]
    main["sources"].extend(s for s in other["sources"] if s not in main["sources"])
    main["member_ids"].extend(i for i in other["member_ids"] if i not in main["member_ids"])


def dedupe(events: list[dict]) -> list[dict]:
    """依開始日分組後兩兩比對，合併重複活動。輸入順序即優先順序。"""
    by_start: dict[str, list[dict]] = {}
    result: list[dict] = []
    for ev in events:
        bucket = by_start.setdefault(ev["start"], [])
        for kept in bucket:
            if is_same_event(kept, ev):
                merge_into(kept, ev)
                break
        else:  # 沒有找到重複 → 新增
            bucket.append(ev)
            result.append(ev)
    return result


# ---------------------------------------------------------------- 新增判定

def mark_new(events: list[dict], seen: dict[str, str], today: str,
             baseline_date: str | None = None) -> bool:
    """依 seen.json 判定每筆活動的 first_seen 與 is_new，並更新 seen。

    「今日新增」= 第一次出現日期是今天。用日期判斷（而不是「這次才出現」），
    所以同一天重跑多次（排程補跑、手動執行）結果都一樣，不會把新增歸零。

    baseline_date：第一次建立資料的日期。那一天所有活動都是「第一次出現」，
    但只算基準、不算新增，避免第一則推播被灌爆。
    回傳今天是否為基準日。
    """
    baseline = (not seen) or baseline_date == today
    for ev in events:
        known = [seen[i] for i in ev["member_ids"] if i in seen]
        ev["first_seen"] = min(known) if known else today
        ev["is_new"] = (not baseline) and ev["first_seen"] == today
        for i in ev["member_ids"]:
            seen.setdefault(i, ev["first_seen"])
    # 清掉太舊的紀錄
    cutoff = add_days(today, -SEEN_KEEP_DAYS)
    for i in [i for i, d in seen.items() if d < cutoff]:
        del seen[i]
    return baseline


# ---------------------------------------------------------------- 主流程

def main() -> int:
    today = today_tpe().isoformat()
    prev_events = load_json(SITE_DATA / "events.json", {}).get("events", [])
    prev_attrs = load_json(SITE_DATA / "attractions.json", {}).get("attractions", [])

    events, ev_status = run_sources(EVENT_SOURCES, prev_events, "source")
    attrs, at_status = run_sources(ATTRACTION_SOURCES, prev_attrs, "id")

    # 只保留雙北、尚未結束的活動
    events = [e for e in events
              if e.get("start") and (e.get("end") or e["start"]) >= today
              and e.get("city") in ("臺北市", "新北市")
              and not is_not_event(e["title"])]  # 濾掉公告、補助、徵件等非活動訊息
    events = dedupe(events)

    seen = load_json(SEEN_FILE, {})
    state = load_json(STATE_FILE, {})
    # 舊版沒有 state.json：seen 裡最早的日期就是基準日
    state.setdefault("baseline_date", min(seen.values()) if seen else today)
    baseline = mark_new(events, seen, today, state["baseline_date"])

    events.sort(key=lambda e: (e["start"], e["title"]))
    attrs.sort(key=lambda a: (a.get("city") or "", a.get("district") or "", a["name"]))

    generated = datetime.now(TPE).isoformat(timespec="seconds")
    write_json(SITE_DATA / "events.json", {
        "generated_at": generated, "date": today, "baseline": baseline, "events": events})
    write_json(SITE_DATA / "attractions.json", {
        "generated_at": generated, "attractions": attrs})
    write_json(SITE_DATA / "meta.json", {
        "generated_at": generated, "date": today, "baseline": baseline,
        "sources": {**ev_status, **at_status}}, pretty=True)
    write_json(SEEN_FILE, dict(sorted(seen.items())), pretty=True)
    write_json(STATE_FILE, state, pretty=True)

    new_count = sum(e["is_new"] for e in events)
    print(f"完成：活動 {len(events)} 筆（今日新增 {new_count}），景點 {len(attrs)} 筆，基準模式={baseline}")
    # 全部來源都失敗時回傳錯誤碼，讓 Actions 顯示失敗
    all_failed = not any(s["ok"] for s in {**ev_status, **at_status}.values())
    return 1 if all_failed else 0


if __name__ == "__main__":
    sys.exit(main())
