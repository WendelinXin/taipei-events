"""文化部藝文資訊平台（cloud.culture.tw）。

API：https://cloud.culture.tw/frontsite/trans/SearchShowAction.do?method=doFindTypeJ&category=N
這是全國資料，所以只保留場地地址在臺北市或新北市的場次。
"""
from __future__ import annotations

from common import detect_city, http_get, parse_date
from sources.base import make_event

API = "https://cloud.culture.tw/frontsite/trans/SearchShowAction.do"
DETAIL = "https://cloud.culture.tw/frontsite/inquiry/eventInquiryAction.do?method=showEventDetail&uid={uid}"

# 文化部分類代碼 → 本站類別
CATEGORY_MAP = {
    "1": "音樂表演",
    "4": "親子",
    "6": "展覽",
    "15": "其他活動",
    "17": "演唱會",
}


def events() -> list[dict]:
    """抓取各分類並篩出雙北場次。"""
    result = []
    for code, category in CATEGORY_MAP.items():
        rows = http_get(API, params={"method": "doFindTypeJ", "category": code}).json()
        before = len(result)
        for r in rows:
            # 一個活動可能有多個場次（不同城市巡演），只取雙北的場次
            shows = [s for s in r.get("showInfo") or [] if detect_city(s.get("location"))]
            if not shows:
                continue
            first = shows[0]
            start = parse_date(r.get("startDate")) or parse_date(first.get("time"))
            if not start:
                continue
            end = parse_date(r.get("endDate")) or parse_date(first.get("endTime"))
            # 多場次時在 time 欄位註明場次數與第一場時間
            first_time = (first.get("time") or "")[11:16]
            time_text = first_time if first_time and first_time != "00:00" else ""
            if len(shows) > 1:
                time_text = f"雙北共 {len(shows)} 場" + (f"，首場 {time_text}" if time_text else "")
            result.append(make_event(
                source="culture", source_name="文化部藝文資訊平台",
                native_id=r.get("UID"), title=r.get("title", ""),
                start=start, end=end, description=r.get("descriptionFilterHtml", ""),
                venue=first.get("locationName", ""), address=first.get("location", ""),
                time_text=time_text, price=first.get("price", ""),
                url=r.get("sourceWebPromote") or DETAIL.format(uid=r.get("UID")),
                image=r.get("imageUrl", ""),
                lat=_to_float(first.get("latitude")), lng=_to_float(first.get("longitude")),
                base_categories=[category],
                organizer=r.get("showUnit") or "、".join(r.get("masterUnit") or []),
            ))
        # 每個分類的全國筆數與雙北筆數，方便從 log 判斷是哪個分類出問題
        print(f"       文化部分類 {code}（{category}）：全國 {len(rows)} 筆，雙北 {len(result) - before} 筆")
    return result


def _to_float(value) -> float | None:
    """座標轉數字，空值回傳 None。"""
    try:
        return float(value)
    except (TypeError, ValueError):
        return None
