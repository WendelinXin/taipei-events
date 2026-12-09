"""臺北市立動物園行事曆（data.taipei）。

API：https://data.taipei/api/v1/dataset/{rid}?scope=resourceAquire&limit=1000&offset=N
資料集頁面：https://data.taipei/dataset/detail?id=61ff4b3a-8a8a-47e4-96ec-e180b2abbfdb

問題點：同一個活動每週一場就有一筆（例如「保母講古」每週三），
直接列出會洗版，所以這裡把「同標題＋同連結」的場次合併成一筆，
日期顯示為第一場到最後一場，場次資訊放在 time 欄位。
"""
from __future__ import annotations

from collections import defaultdict

from common import http_get, parse_date, today_tpe
from sources.base import make_event

RID = "45c9007d-cb50-4f74-bc87-519fcd00758d"
API = f"https://data.taipei/api/v1/dataset/{RID}"


def fetch_all(page_size: int = 1000) -> list[dict]:
    """依 offset 分頁抓完全部資料。"""
    rows: list[dict] = []
    offset = 0
    while True:
        data = http_get(API, params={"scope": "resourceAquire", "limit": page_size,
                                     "offset": offset}).json()
        result = data.get("result") or {}
        batch = result.get("results") or []
        rows.extend(batch)
        offset += len(batch)
        if not batch or offset >= int(result.get("count") or 0):
            break
    return rows


def events() -> list[dict]:
    """把每個場次分組合併後輸出活動。"""
    today = today_tpe().isoformat()
    groups: dict[tuple, list[dict]] = defaultdict(list)
    for r in fetch_all():
        start = parse_date(r.get("d_startdate"))
        end = parse_date(r.get("d_enddate")) or start
        if not start or end < today:  # 已結束的場次不需要
            continue
        key = (r.get("d_title", "").strip(), r.get("d_site_url", ""))
        groups[key].append({**r, "_start": start, "_end": end})

    result = []
    for (title, url), rows in groups.items():
        rows.sort(key=lambda x: x["_start"])
        first = rows[0]
        # 場次說明：多場時寫「共 N 場」並附上週期（d_brief 常是「每週三」）
        if len(rows) > 1:
            time_text = f"{first.get('d_brief') or ''} {first.get('d_time') or ''}（共 {len(rows)} 場）"
        else:
            time_text = first.get("d_time") or ""
        lng, lat = _parse_point(first.get("d_geo"))
        result.append(make_event(
            source="tp-zoo", source_name="臺北市立動物園",
            native_id=f"{title}|{url}", title=f"{first.get('d_category', '')}：{title}".lstrip("："),
            start=first["_start"], end=max(r["_end"] for r in rows),
            # 動物園的摘要欄位常是空的，改用「週期＋時間＋地點」組成說明
            description=first.get("d_summary") or "{}{} 在{}舉行".format(
                first.get("d_brief") or "", f" {first.get('d_time')}" if first.get("d_time") else "",
                first.get("d_location") or "動物園"),
            venue=f"臺北市立動物園 {first.get('d_location') or ''}".strip(),
            address=first.get("d_address") or "臺北市文山區新光路二段30號",
            city="臺北市", time_text=time_text.strip(), url=url,
            image=first.get("d_pic_url") or "", lat=lat, lng=lng,
            base_categories=["親子"],
        ))
    return result


def _parse_point(wkt: str | None) -> tuple[float | None, float | None]:
    """解析 WKT 座標，例如 MULTIPOINT((121.58,24.99)) → (121.58, 24.99)。"""
    if not wkt:
        return None, None
    try:
        nums = wkt[wkt.rindex("(") + 1: wkt.index(")")].replace(" ", ",").split(",")
        nums = [n for n in nums if n]
        return float(nums[0]), float(nums[1])
    except (ValueError, IndexError):
        return None, None
