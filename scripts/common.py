"""共用工具：HTTP 連線、日期解析、HTML 清理、行政區判斷、類別判斷、摘要產生。

所有資料來源模組與 build.py 都會用到這裡的函式。
"""
from __future__ import annotations

import html
import re
import time
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import requests

# 台北時區：所有「今天」「新增日期」都以台北時間為準
TPE = ZoneInfo("Asia/Taipei")

# 自訂 User-Agent，避免部分政府網站拒絕沒有 UA 的請求
HEADERS = {
    "User-Agent": "taipei-events/1.0 (personal use; +https://github.com)",
    "Accept": "application/json, text/csv, */*",
}


def today_tpe() -> date:
    """回傳台北時間的今天日期。"""
    return datetime.now(TPE).date()


def http_get(url: str, *, params: dict | None = None, headers: dict | None = None,
             retries: int = 3, timeout: int = 30) -> requests.Response:
    """發送 GET 請求，失敗時最多重試 retries 次（間隔遞增）。

    政府 API 偶爾會逾時或回 5xx，重試可以大幅降低整體失敗率。
    """
    merged = {**HEADERS, **(headers or {})}
    last_err: Exception | None = None
    for attempt in range(retries):
        try:
            resp = requests.get(url, params=params, headers=merged, timeout=timeout)
            resp.raise_for_status()
            return resp
        except requests.RequestException as err:  # 連線錯誤、逾時、4xx/5xx 都會進來
            last_err = err
            time.sleep(2 * (attempt + 1))
    raise RuntimeError(f"GET {url} 失敗：{last_err}")


# ---------------------------------------------------------------- 日期解析

# 支援的日期格式：2026-12-01、2026/12/1、2026-12-01 00:00:00 +08:00、12/14/2026
_DATE_PATTERNS = [
    (re.compile(r"(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})"), ("y", "m", "d")),
    (re.compile(r"(\d{1,2})/(\d{1,2})/(\d{4})"), ("m", "d", "y")),
]


def parse_date(value: str | None) -> str | None:
    """把各種日期字串轉成 ISO 格式（YYYY-MM-DD）；無法解析時回傳 None。"""
    if not value:
        return None
    text = str(value).strip()
    for pattern, order in _DATE_PATTERNS:
        m = pattern.search(text)
        if m:
            parts = dict(zip(order, (int(g) for g in m.groups())))
            try:
                return date(parts["y"], parts["m"], parts["d"]).isoformat()
            except ValueError:  # 例如 2/30 這種不存在的日期
                return None
    return None


def fmt_md(iso: str | None) -> str:
    """ISO 日期轉成 MM/DD，給推播與複製文字使用。"""
    if not iso:
        return ""
    d = date.fromisoformat(iso)
    return f"{d.month:02d}/{d.day:02d}"


def date_range_text(start: str | None, end: str | None) -> str:
    """產生日期區間文字：同一天只顯示一次，跨年才顯示年份。"""
    if not start:
        return ""
    s = date.fromisoformat(start)
    e = date.fromisoformat(end) if end else s
    if s == e:
        return f"{s.year}/{s.month:02d}/{s.day:02d}"
    return f"{s.year}/{s.month:02d}/{s.day:02d} – {e.year}/{e.month:02d}/{e.day:02d}"


# ---------------------------------------------------------------- 文字清理

_TAG_RE = re.compile(r"<[^>]+>")
_BR_RE = re.compile(r"<br\s*/?>|</p>", re.I)
_SPACE_RE = re.compile(r"[ \t　\xa0]+")


def strip_html(text: str | None) -> str:
    """去掉 HTML 標籤與多餘空白，保留換行，回傳純文字。"""
    if not text:
        return ""
    text = _BR_RE.sub("\n", str(text))
    text = _TAG_RE.sub("", text)
    text = html.unescape(text)
    text = text.replace("\r", "")
    text = _SPACE_RE.sub(" ", text)
    # 連續多個空行壓成一個
    text = re.sub(r"\n\s*\n+", "\n", text)
    return text.strip()


def normalize_title(title: str) -> str:
    """去重用的標題正規化：全形轉半形、移除空白與標點、轉小寫。"""
    # 全形英數與符號（U+FF01–FF5E）轉半形
    t = "".join(chr(ord(c) - 0xFEE0) if 0xFF01 <= ord(c) <= 0xFF5E else c for c in title)
    t = t.lower()
    # 只留中日韓文字與英數字
    return re.sub(r"[^\w一-鿿]", "", t).replace("_", "")


# ---------------------------------------------------------------- 城市與行政區

TAIPEI_DISTRICTS = [
    "中正區", "大同區", "中山區", "松山區", "大安區", "萬華區",
    "信義區", "士林區", "北投區", "內湖區", "南港區", "文山區",
]
NTPC_DISTRICTS = [
    "板橋區", "三重區", "中和區", "永和區", "新莊區", "新店區", "樹林區", "鶯歌區",
    "三峽區", "淡水區", "汐止區", "瑞芳區", "土城區", "蘆洲區", "五股區", "泰山區",
    "林口區", "深坑區", "石碇區", "坪林區", "三芝區", "石門區", "八里區", "平溪區",
    "雙溪區", "貢寮區", "金山區", "萬里區", "烏來區",
]


def detect_city(text: str | None) -> str | None:
    """從地址判斷城市，只認雙北；「台北」統一寫成「臺北」。"""
    if not text:
        return None
    if "新北" in text:
        return "新北市"
    if "臺北" in text or "台北" in text:
        return "臺北市"
    return None


def detect_district(text: str | None, city: str | None = None) -> str | None:
    """從地址或地點文字找出行政區。

    先比對已知行政區名稱清單（比用正規表示式切字更不容易誤判），
    兩市都有「中正區」以外不重名，若已知城市就只比對該城市的清單。
    """
    if not text:
        return None
    if city == "臺北市":
        candidates = TAIPEI_DISTRICTS
    elif city == "新北市":
        candidates = NTPC_DISTRICTS
    else:
        candidates = TAIPEI_DISTRICTS + NTPC_DISTRICTS
    for name in candidates:
        if name in text:
            return name
    # 地址有時省略「區」字，例如「新北市板橋文化路」
    for name in candidates:
        if city and f"{city}{name[:-1]}" in text:
            return name
    return None


def city_of_district(district: str | None) -> str | None:
    """由行政區反推城市。"""
    if district in TAIPEI_DISTRICTS:
        return "臺北市"
    if district in NTPC_DISTRICTS:
        return "新北市"
    return None


# ---------------------------------------------------------------- 類別判斷

# 網站與推播使用的固定類別（順序即顯示順序）
CATEGORIES = ["展覽", "市集", "節慶", "演唱會", "親子", "音樂表演", "其他活動"]

# 關鍵字規則：標題或摘要符合就加上該類別。
# 「展」單字太容易誤判（展開、展現），所以只用明確的展覽詞彙。
_KEYWORD_RULES = [
    ("市集", re.compile(r"市集|農夫市|二手|跳蚤|手作市|創意市|假日市場")),
    ("節慶", re.compile(r"節慶|藝術節|音樂節|文化節|燈節|燈會|祭典?|嘉年華|跨年|"
                       r"聖誕|耶誕|中秋|端午|元宵|春節|新年|萬聖|花季|季活動")),
    ("演唱會", re.compile(r"演唱會|concert|巡演|巡迴演出|live\s*tour", re.I)),
    ("親子", re.compile(r"親子|兒童|小朋友|孩童|童趣|寶寶|家庭日|繪本|故事屋|說故事")),
    ("展覽", re.compile(r"特展|展覽|個展|聯展|藝術展|攝影展|書展|畫展|博覽會|展出|展期|典藏展|常設展")),
]


_FESTIVAL_TAIL = re.compile(r"(?<![季章環調音])節[」』》)）]?$")


def is_not_event(title: str) -> bool:
    """判斷是否為公告、補助、徵件等「不是活動」的訊息（新北市資料常混入）。"""
    return bool(_NOT_EVENT.search(title))


_NOT_EVENT = re.compile(r"公告|會議紀錄|補助|徵件|徵稿|徵選|開放申請|得獎名單|宣導|招標|甄選|甄試|"
                        r"錄取|作業要點|正式實施|歡迎(大家)?(轉知)?分享|周邊館|POSTCARD", re.I)


def categorize(title: str, text: str = "", base: list[str] | None = None) -> list[str]:
    """回傳活動的類別清單（可多個）。

    base 是資料來源本身就有的分類（例如文化部的「展覽」），
    再用關鍵字從標題與內容補判，最後依 CATEGORIES 順序排序。
    """
    cats = set(base or [])
    # 先只看標題：說明裡常順帶提到「聖誕」「親子」等字，拿來判斷容易誤判
    for name, pattern in _KEYWORD_RULES:
        if pattern.search(title):
            cats.add(name)
    # 標題判斷不出來時，才用說明前 120 字補判比較不會誤判的類別
    if not cats:
        for name, pattern in _KEYWORD_RULES:
            if name in ("展覽", "市集", "演唱會") and pattern.search(text[:120]):
                cats.add(name)
    # 標題以「節」結尾通常是節慶（例如「客庄產業節」「美食節」），但排除「季節」「章節」
    if _FESTIVAL_TAIL.search(title.strip()):
        cats.add("節慶")
    if not cats:
        cats.add("其他活動")
    # 有其他明確類別時就不需要「其他活動」
    if len(cats) > 1:
        cats.discard("其他活動")
    return [c for c in CATEGORIES if c in cats]


# ---------------------------------------------------------------- 摘要

_SENTENCE_END = re.compile(r"(?<=[。！？!?])")
_URL_RE = re.compile(r"https?://\S+")


def make_summary(title: str, description: str, *, fallback_parts: list[str] | None = None,
                 limit: int = 80) -> str:
    """產生卡片摘要（約 60～80 字）。

    1. 清掉 HTML、網址與重複的標題文字
    2. 依句號等標點斷句，取前一到兩句；超過 limit 字就截斷加「…」
    3. 沒有說明或說明只是重複標題時，用 fallback_parts（地點、票價等）組一句
    """
    text = strip_html(description)
    text = _URL_RE.sub("", text)
    text = text.replace("\n", " ").strip()
    # 去掉開頭重複的標題（很多來源的說明第一句就是標題）
    norm_title = normalize_title(title)
    if text.startswith(title):
        text = text[len(title):].lstrip(" ，,：:、-—")

    # 說明太短或內容就是標題 → 改用其他欄位
    if len(text) < 8 or normalize_title(text) == norm_title:
        parts = [p.strip() for p in (fallback_parts or []) if p and p.strip()]
        return "｜".join(parts)[:limit]

    summary = ""
    for sentence in _SENTENCE_END.split(text):
        sentence = sentence.strip()
        if not sentence:
            continue
        if summary and len(summary) + len(sentence) > limit:
            break  # 已經有一句，再加會超過上限就停
        summary += sentence
        if len(summary) >= limit * 0.6:
            break  # 夠長了，不必再加下一句
    if len(summary) > limit:
        summary = summary[: limit - 1].rstrip() + "…"
    return summary


def add_days(iso: str, days: int) -> str:
    """ISO 日期加減天數。"""
    return (date.fromisoformat(iso) + timedelta(days=days)).isoformat()
