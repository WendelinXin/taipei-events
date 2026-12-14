"""資料品質報告：印出各類別數量、未分區比例與各類別範例標題，方便檢查分類規則。

執行：python scripts/report.py（需先跑過 build.py）
"""
import json
from collections import Counter
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "site" / "data" / "events.json"


def main() -> None:
    events = json.loads(DATA.read_text(encoding="utf-8"))["events"]
    print(f"活動總數：{len(events)}")

    # 各來源與各類別數量
    print("來源：", dict(Counter(s["name"] for e in events for s in e["sources"])))
    print("類別：", dict(Counter(c for e in events for c in e["categories"])))

    # 行政區判斷不到的比例（太高代表地址解析需要加強）
    no_dist = [e for e in events if not e.get("district")]
    print(f"未分區：{len(no_dist)} 筆（{len(no_dist) * 100 // max(len(events), 1)}%）")
    print("未分區來源：", dict(Counter(e["source"] for e in no_dist)))

    # 沒有摘要的筆數
    print("無摘要：", sum(not e.get("summary") for e in events))
    print("跨來源合併：", sum(len(e["member_ids"]) > 1 for e in events))

    # 每個類別列幾筆範例，用來檢查關鍵字規則有沒有誤判
    for cat in ["市集", "節慶", "演唱會", "親子", "展覽", "其他活動"]:
        sample = [e["title"] for e in events if cat in e["categories"]][:12]
        print(f"\n== {cat} 範例 ==")
        for t in sample:
            print("  ", t[:60])

    print("\n== 無摘要範例（檢查摘要規則用） ==")
    for e in [e for e in events if not e.get("summary")][:8]:
        print(f"  [{e['source']}] {e['title'][:30]}｜說明 {len(e['description'])} 字："
              f"{e['description'][:60]!r}｜票價 {e['price'][:20]!r}")

    print("\n== 摘要範例 ==")
    for e in events[:8]:
        print(f"  {e['title'][:30]} → {e['summary']}")


if __name__ == "__main__":
    main()
