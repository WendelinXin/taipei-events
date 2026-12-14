"""新北市資料開放平臺（data.ntpc.gov.tw）。

API 格式：https://data.ntpc.gov.tw/api/datasets/{id}/json?page=0&size=1000
資料集 id 可在 https://data.ntpc.gov.tw/openapi 查到。
"""
from __future__ import annotations

from common import http_get, parse_date
from sources.base import make_attraction, make_event

API = "https://data.ntpc.gov.tw/api/datasets/{id}/json"

# 使用的資料集 id
CULTURE_EVENTS = "781b822e-214a-4b9a-b4db-32c9f4626d98"   # 新北市政府文化局藝文活動
RECENT_EVENTS = "029e3fc2-1927-4534-8702-da7323be969b"    # 新北市政府近期活動
HAKKA_EVENTS = "4001b8d2-2b1d-4466-8515-134326471842"     # 新北客家文化活動
ATTRACTIONS = "b3a30a19-4b89-4da2-8d99-18200dc5dfde"      # 新北市觀光旅遊景點(中文)

DATASET_PAGE = "https://data.ntpc.gov.tw/datasets/{id}"


def fetch_all(dataset_id: str, page_size: int = 1000, max_pages: int = 20) -> list[dict]:
    """逐頁抓取整個資料集，直到某頁筆數不足一頁為止。"""
    rows: list[dict] = []
    for page in range(max_pages):
        data = http_get(API.format(id=dataset_id), params={"page": page, "size": page_size}).json()
        rows.extend(data)
        if len(data) < page_size:
            break
    return rows


def culture_events() -> list[dict]:
    """新北市政府文化局藝文活動。"""
    events = []
    for r in fetch_all(CULTURE_EVENTS):
        start = parse_date(r.get("startdate"))
        if not start:
            continue
        events.append(make_event(
            source="ntpc-culture", source_name="新北市文化局",
            native_id=r.get("link") or r.get("title"),  # 沒有 id 欄位，用連結當唯一值
            title=r.get("title", ""), start=start, end=parse_date(r.get("enddate")),
            description=r.get("description", ""), venue=r.get("author", ""),
            city="新北市", url=r.get("link", ""),
        ))
    return events


def recent_events() -> list[dict]:
    """新北市政府近期活動（市府各機關發布的活動）。"""
    events = []
    for r in fetch_all(RECENT_EVENTS):
        start = parse_date(r.get("activeDate"))
        if not start:
            continue
        # className 是來源分類，例如「藝文休閒」「其他」，交給關鍵字規則補判
        events.append(make_event(
            source="ntpc-recent", source_name="新北市政府近期活動",
            native_id=r.get("id") or r.get("title"),
            title=r.get("title", ""), start=start, end=parse_date(r.get("activeEndDate")),
            description=r.get("description", ""), venue=r.get("place", ""),
            address=r.get("address", ""), city="新北市", price=r.get("money", ""),
            url=r.get("aboutUrl") or DATASET_PAGE.format(id=RECENT_EVENTS),
            image=r.get("picUrl", ""),
        ))
    return events


def hakka_events() -> list[dict]:
    """新北客家文化活動（只有單一日期）。"""
    events = []
    for r in fetch_all(HAKKA_EVENTS):
        start = parse_date(r.get("date"))
        if not start:
            continue
        events.append(make_event(
            source="ntpc-hakka", source_name="新北市客家事務局",
            native_id=f"{start}-{r.get('title')}",
            title=r.get("title", ""), start=start,
            description=r.get("description", ""), city="新北市",
            url=r.get("url") or "https://www.hakka.ntpc.gov.tw/",
        ))
    return events


def attractions() -> list[dict]:
    """新北市觀光旅遊景點。"""
    items = []
    for r in fetch_all(ATTRACTIONS):
        items.append(make_attraction(
            source="ntpc", native_id=r.get("Id") or r.get("Name"),
            name=r.get("Name", ""), description=r.get("Toldescribe") or r.get("Description", ""),
            address=r.get("Add", ""), city="新北市", district=r.get("Zone") or None,
            open_time=r.get("Opentime", ""), ticket=r.get("Ticketinfo", ""),
            tel=r.get("Tel", ""), url=r.get("Website", ""),
            tags=[r.get("Class1"), r.get("Class2"), r.get("Class3")],
            lat=_to_float(r.get("Py")), lng=_to_float(r.get("Px")),
        ))
    return items


def _to_float(value) -> float | None:
    """座標字串轉數字，空值或格式錯誤回傳 None。"""
    try:
        return float(value)
    except (TypeError, ValueError):
        return None
