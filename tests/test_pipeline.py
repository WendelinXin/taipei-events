"""單元測試：不連網，用假資料驗證解析、分類、摘要、去重、新增判定與推播訊息。

執行：python -m pytest -q
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import build  # noqa: E402
import notify  # noqa: E402
from common import categorize, detect_district, make_summary, parse_date  # noqa: E402
from sources import culture, taipei_zoo  # noqa: E402
from sources.base import make_event  # noqa: E402


# ---------------------------------------------------------------- common

def test_parse_date_formats():
    # 各來源實際出現過的日期格式
    assert parse_date("2026-12-01 00:00:00 +08:00") == "2026-12-01"
    assert parse_date("2026/12/2") == "2026-12-02"
    assert parse_date("12/14/2026") == "2026-12-14"
    assert parse_date("") is None
    assert parse_date("2026/02/30") is None


def test_detect_district():
    assert detect_district("新北市板橋區文化路一段266號", "新北市") == "板橋區"
    assert detect_district("105 臺北市松山區敦化北路340之9號") == "松山區"
    assert detect_district("線上活動") is None


def test_categorize_keywords():
    assert categorize("2026新北山客尞尞客庄產業節") == ["節慶"]
    assert categorize("板橋聖誕手作市集") == ["市集", "節慶"]
    assert categorize("無尾熊繁殖策略", base=["親子"]) == ["親子"]
    assert categorize("地政有獎徵答") == ["其他活動"]
    # 「展開」不能被判成展覽
    assert categorize("活動即將展開") == ["其他活動"]


def test_summary_strips_html_and_title():
    title = "臺北天文館跨年特展"
    desc = ("臺北天文館跨年特展「星塵之眼」2026年12月1日開幕，即日起至2027年3月1日免費參觀。"
            "<br>\r\n五個展區從梵谷筆下的夜空出發。<img alt='x'>")
    s = make_summary(title, desc)
    assert "<" not in s and s.startswith("「星塵之眼」")
    assert len(s) <= 80


def test_summary_fallback_when_empty():
    assert make_summary("保母講古", "", fallback_parts=["票價：免費", ""]) == "票價：免費"


# ---------------------------------------------------------------- 來源解析

def test_zoo_groups_weekly_sessions(monkeypatch):
    rows = [
        {"d_category": "保母講古", "d_title": "無尾熊繁殖", "d_brief": "每週三",
         "d_startdate": d, "d_enddate": d, "d_time": "11:00-11:25", "d_location": "無尾熊館",
         "d_geo": "MULTIPOINT((121.5827058,24.9983016))", "d_site_url": "https://zoo/x",
         "d_address": "臺北市文山區新光路二段30號"}
        for d in ("2099/1/7", "2099/1/14", "2099/1/21")
    ]
    monkeypatch.setattr(taipei_zoo, "fetch_all", lambda: rows)
    events = taipei_zoo.events()
    assert len(events) == 1
    ev = events[0]
    assert (ev["start"], ev["end"]) == ("2099-01-07", "2099-01-21")
    assert "共 3 場" in ev["time"] and ev["district"] == "文山區" and ev["categories"] == ["親子"]
    assert ev["lat"] == 24.9983016


def test_culture_keeps_only_shuangbei(monkeypatch):
    def fake_get(url, params=None, **kw):
        class R:
            def json(self):
                if params["category"] != "6":
                    return []
                return [
                    {"UID": "a", "title": "台南展", "startDate": "2099/01/01", "endDate": "2099/02/01",
                     "showInfo": [{"location": "臺南市中西區", "time": "2099/01/01 10:00:00"}]},
                    {"UID": "b", "title": "攝影展", "startDate": "2099/01/01", "endDate": "2099/02/01",
                     "descriptionFilterHtml": "一場關於光影的攝影展覽，邀請大家前來欣賞。",
                     "showInfo": [{"location": "新北市板橋區文化路一段266號", "locationName": "某藝廊",
                                   "time": "2099/01/01 10:00:00", "price": "免費"}]},
                ]
        return R()
    monkeypatch.setattr(culture, "http_get", fake_get)
    events = culture.events()
    assert [e["title"] for e in events] == ["攝影展"]
    assert events[0]["city"] == "新北市" and events[0]["district"] == "板橋區"
    assert events[0]["time"] == "10:00"


# ---------------------------------------------------------------- 去重與新增

def _ev(source, nid, title, start="2099-01-01", city="臺北市", desc=""):
    return make_event(source=source, source_name=source, native_id=nid, title=title,
                      start=start, city=city, description=desc, url=f"https://{source}/{nid}")


def test_dedupe_merges_similar_titles():
    a = _ev("tp-travel", "1", "臺北天文館「星塵之眼」跨年特展")
    b = _ev("culture", "x", "臺北天文館 星塵之眼 跨年特展", desc="比較長的說明文字。" * 5)
    c = _ev("culture", "y", "完全不同的活動")
    result = build.dedupe([a, b, c])
    assert len(result) == 2
    merged = result[0]
    assert merged["member_ids"] == ["tp-travel:1", "culture:x"]
    assert len(merged["sources"]) == 2
    assert merged["description"].startswith("比較長")


def test_mark_new_baseline_then_new():
    seen = {}
    first = [_ev("tp-travel", "1", "A活動")]
    assert build.mark_new(first, seen, "2099-01-01") is True
    assert first[0]["is_new"] is False  # 第一次執行只建立基準

    second = [_ev("tp-travel", "1", "A活動"), _ev("tp-travel", "2", "B活動")]
    assert build.mark_new(second, seen, "2099-01-02") is False
    assert [e["is_new"] for e in second] == [False, True]
    assert second[0]["first_seen"] == "2099-01-01"


# ---------------------------------------------------------------- 推播訊息

def test_message_fits_telegram_limit():
    events = []
    for i in range(300):
        ev = _ev("culture", str(i), f"非常長的活動名稱第{i}號" * 3, start="2099-01-03")
        ev["is_new"] = True
        events.append(ev)
    data = {"date": "2099-01-01", "baseline": False, "events": events}
    meta = {"sources": {"culture": {"name": "文化部", "ok": False}}}
    text = notify.build_message(data, meta, "https://example.github.io/taipei-events/")
    assert len(text) <= notify.TELEGRAM_LIMIT
    assert "今日新增 300 筆" in text and "抓取失敗" in text and "還有" in text


def test_festival_not_from_description():
    # 說明提到聖誕，但標題是故事屋 → 不該被判成節慶
    assert categorize("彩虹故事屋", "聖誕節特別場，歡迎小朋友參加") == ["親子"]


def test_not_event_filter():
    from common import is_not_event
    assert is_not_event("公告新北市政府文化局會議紀錄")
    assert is_not_event("2026年度第一期各類別常態補助")
    assert not is_not_event("板橋聖誕手作市集")


def test_district_from_title_when_no_address():
    ev = make_event(source="tp-travel", source_name="x", native_id="9", title="特展",
                    start="2099-01-01", city="臺北市", description="地點在士林區的天文館")
    assert ev["district"] == "士林區"


def test_summary_fallback_uses_organizer():
    ev = make_event(source="culture", source_name="x", native_id="1", title="音樂會",
                    start="2099-01-01", city="臺北市", price="500", organizer="某樂團")
    assert ev["summary"] == "主辦：某樂團｜票價：500"


def test_rerun_same_day_keeps_new():
    # 同一天重跑（備援排程、手動執行）時，今日新增不能被歸零
    seen = {"tp-travel:1": "2099-01-01"}
    evs = [_ev("tp-travel", "1", "A活動"), _ev("tp-travel", "2", "B活動")]
    build.mark_new(evs, seen, "2099-01-02", "2099-01-01")
    again = [_ev("tp-travel", "1", "A活動"), _ev("tp-travel", "2", "B活動")]
    build.mark_new(again, seen, "2099-01-02", "2099-01-01")
    assert [e["is_new"] for e in again] == [False, True]


def test_baseline_day_rerun_stays_baseline():
    seen = {}
    build.mark_new([_ev("tp-travel", "1", "A")], seen, "2099-01-01", "2099-01-01")
    again = [_ev("tp-travel", "1", "A")]
    assert build.mark_new(again, seen, "2099-01-01", "2099-01-01") is True
    assert again[0]["is_new"] is False


def test_source_sudden_drop_uses_previous():
    # 來源回應成功但筆數驟降 → 沿用上次資料並標記失敗
    prev = [_ev("culture", str(i), f"活動{i}") for i in range(100)]
    sources = [("culture", "文化部", lambda: prev[:10])]
    items, status = build.run_sources(sources, prev, "source")
    assert len(items) == 100 and status["culture"]["ok"] is False
    assert "驟降" in status["culture"]["error"]
    # 正常波動不受影響
    items, status = build.run_sources([("culture", "文化部", lambda: prev[:80])], prev, "source")
    assert len(items) == 80 and status["culture"]["ok"] is True
