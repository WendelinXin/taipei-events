"""資料來源共用：統一的活動與景點格式。

每個來源模組都把原始資料轉成 make_event() / make_attraction() 的格式，
build.py 才能一致地整併、去重與輸出。
"""
from __future__ import annotations

from common import (categorize, city_of_district, detect_city, detect_district,
                    make_summary, strip_html)


def make_event(*, source: str, source_name: str, native_id: str, title: str,
               start: str | None, end: str | None = None, description: str = "",
               venue: str = "", address: str = "", city: str | None = None,
               district: str | None = None, time_text: str = "", price: str = "",
               url: str = "", image: str = "", lat: float | None = None,
               lng: float | None = None, base_categories: list[str] | None = None,
               organizer: str = "") -> dict:
    """建立一筆統一格式的活動。

    city / district 沒給時會從地址、地點自動判斷。
    """
    title = strip_html(title).replace("\n", " ").strip()
    desc = strip_html(description)
    # 城市：地址優先，其次地點名稱，最後用來源預設值
    found_city = detect_city(address) or detect_city(venue)
    city = found_city or city
    district = (district or detect_district(address, city) or detect_district(venue, city)
                # 地址空白時（臺北旅遊網常見），再從標題與說明開頭找行政區名稱
                or detect_district(title, city) or detect_district(desc[:300], city))
    if district and not found_city:
        city = city_of_district(district) or city  # 由行政區修正城市
    end = end or start
    if start and end and end < start:  # 來源偶爾把起訖日期填反
        start, end = end, start

    # 摘要的備用內容：沒有說明時用主辦單位與票價組一句，
    # 不重複行政區、地點（卡片的 📍 那行已經有了）
    fallback = [f"主辦：{organizer.strip()}" if organizer.strip() else "",
                f"票價：{price.strip()}" if price.strip() else ""]
    if not any(fallback) and venue.strip():
        fallback = [f"地點：{venue.strip()}"]  # 什麼都沒有時，至少說明在哪裡辦
    return {
        "id": f"{source}:{native_id}",
        "source": source,
        "sources": [{"name": source_name, "url": url}],
        "title": title,
        "categories": categorize(title, desc, base_categories),
        "city": city,
        "district": district,
        "venue": venue.strip(),
        "address": address.strip(),
        "start": start,
        "end": end,
        "time": time_text.strip(),
        "price": price.strip(),
        "url": url,
        "image": image,
        "lat": lat,
        "lng": lng,
        "summary": make_summary(title, desc, fallback_parts=fallback),
        "description": desc[:2000],  # 太長的說明截斷，控制網站資料檔大小
        "member_ids": [f"{source}:{native_id}"],  # 去重合併後會累積多個來源的 id
    }


def make_attraction(*, source: str, native_id: str, name: str, description: str = "",
                    address: str = "", city: str | None = None, district: str | None = None,
                    open_time: str = "", ticket: str = "", url: str = "", tel: str = "",
                    image: str = "", tags: list[str] | None = None,
                    lat: float | None = None, lng: float | None = None) -> dict:
    """建立一筆統一格式的景點。"""
    desc = strip_html(description)
    city = detect_city(address) or city
    district = district or detect_district(address, city)
    return {
        "id": f"{source}:{native_id}",
        "name": strip_html(name),
        "city": city,
        "district": district,
        "address": address.strip(),
        "open_time": strip_html(open_time),
        "ticket": strip_html(ticket),
        "tel": tel.strip(),
        "url": url,
        "image": image,
        "tags": [t for t in (tags or []) if t],
        "lat": lat,
        "lng": lng,
        "summary": make_summary(name, desc, fallback_parts=[district or "", ticket]),
        "description": desc[:600],
    }
