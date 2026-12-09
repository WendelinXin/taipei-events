"""臺北旅遊網 Open API（www.travel.taipei/open-api）。

- 活動展演：/open-api/zh-tw/Events/Activity?page=N
- 景點：    /open-api/zh-tw/Attractions/All?page=N
每頁最多 30 筆，回傳 {"total": 總數, "data": [...]}。必須帶 Accept: application/json。
"""
from __future__ import annotations

from common import http_get, parse_date
from sources.base import make_attraction, make_event

BASE = "https://www.travel.taipei/open-api/zh-tw/"
JSON_HEADER = {"Accept": "application/json"}


def fetch_all(path: str, max_pages: int = 50) -> list[dict]:
    """逐頁抓取，抓滿 total 筆或遇到空頁就停。"""
    rows: list[dict] = []
    for page in range(1, max_pages + 1):
        data = http_get(BASE + path, params={"page": page}, headers=JSON_HEADER).json()
        batch = data.get("data") or []
        rows.extend(batch)
        if not batch or len(rows) >= int(data.get("total") or 0):
            break
    return rows


def events() -> list[dict]:
    """臺北旅遊網活動展演。"""
    result = []
    for r in fetch_all("Events/Activity"):
        start = parse_date(r.get("begin"))
        if not start:
            continue
        # links 裡常有「官網」「報名連結」，當作補充資訊放進說明尾端
        extra = " ".join(f"{l.get('subject')}：{l.get('src')}" for l in r.get("links") or [])
        result.append(make_event(
            source="tp-travel", source_name="臺北旅遊網",
            native_id=str(r.get("id")), title=r.get("title", ""),
            start=start, end=parse_date(r.get("end")),
            description=(r.get("description") or "") + ("\n" + extra if extra else ""),
            venue=r.get("organizer", ""), address=r.get("address", ""), city="臺北市",
            district=r.get("distric") or None, price=r.get("ticket", ""),
            url=r.get("url", ""),
            lat=_to_float(r.get("nlat")), lng=_to_float(r.get("elong")),
        ))
    return result


def attractions() -> list[dict]:
    """臺北旅遊網景點。"""
    items = []
    for r in fetch_all("Attractions/All"):
        images = r.get("images") or []
        items.append(make_attraction(
            source="tp", native_id=str(r.get("id")), name=r.get("name", ""),
            description=r.get("introduction", ""), address=r.get("address", ""),
            city="臺北市", district=r.get("distric") or None,
            open_time=r.get("open_time", ""), ticket=r.get("ticket", ""),
            tel=r.get("tel", ""), url=r.get("url", ""),
            image=images[0].get("src", "") if images else "",
            tags=[c.get("name") for c in r.get("category") or []],
            lat=_to_float(r.get("nlat")), lng=_to_float(r.get("elong")),
        ))
    return items


def _to_float(value) -> float | None:
    """座標轉數字，空值回傳 None。"""
    try:
        return float(value)
    except (TypeError, ValueError):
        return None
