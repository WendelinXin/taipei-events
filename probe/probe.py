"""一次性探測：檢查候選活動資料來源能否抓取、筆數與欄位。"""
import json, re, requests
H={"User-Agent":"Mozilla/5.0 (taipei-events probe)","Accept":"*/*"}
def get(url, **kw):
    try:
        r=requests.get(url,headers=H,timeout=30,**kw); return r
    except Exception as e:
        print("  ERR",url,e); return None
def show_json(name,url):
    r=get(url)
    if r is None: return
    print(f"\n### {name}\n  {url}\n  status {r.status_code} type {r.headers.get('content-type')} len {len(r.content)}")
    try:
        j=r.json()
    except Exception:
        print("  text:",r.text[:300].replace("\n"," ")); return
    rows=j
    if isinstance(j,dict):
        for k in ("result","data","Data","XML_Head","records","infos"):
            if k in j: rows=j[k]; break
        if isinstance(rows,dict):
            for k in ("results","Infos","Info","records"):
                if k in rows: rows=rows[k]; break
        if isinstance(rows,dict) and "Info" in rows.get("Infos",{}): rows=rows["Infos"]["Info"]
    if isinstance(rows,list):
        print("  rows",len(rows))
        if rows: print("  keys",list(rows[0].keys())[:30] if isinstance(rows[0],dict) else rows[0]); print("  sample",json.dumps(rows[0],ensure_ascii=False)[:600])
    else:
        print("  json:",json.dumps(j,ensure_ascii=False)[:600])
def datagov(id_):
    r=get(f"https://data.gov.tw/api/v2/rest/dataset/{id_}")
    print(f"\n=== data.gov.tw {id_}")
    if r is None: return
    try:
        j=r.json()["result"]
    except Exception:
        print("  ",r.status_code,r.text[:200]); return
    print("  title",j.get("title"),"| freq",j.get("updateFrequency"),"| org",j.get("publisher"))
    for d in j.get("distribution",[])[:3]:
        print("  dist",d.get("resourceFormat"),d.get("resourceDownloadUrl"))
        u=d.get("resourceDownloadUrl")
        if u and d.get("resourceFormat","").upper() in ("JSON","CSV","XML"):
            if d.get("resourceFormat").upper()=="JSON": show_json("  ->"+str(j.get("title")),u)
            else:
                rr=get(u)
                if rr is not None: print("   ",rr.status_code,len(rr.content),rr.text[:400].replace("\n"," | "))
            break
def datataipei(q):
    r=requests.post("https://data.taipei/api/v2/frontstage/tpeod/dataset.search",json={"q":q,"page":1,"limit":15},headers=H,timeout=30) if False else None
for id_ in ["128616","132264","6478","6012"]:
    datagov(id_)
# 觀光署活動（全國）
show_json("觀光署 活動 JSON","https://media.taiwan.net.tw/XMLReleaseALL_public/activity_C_f.json")
# 網頁（看看有無 JSON/RSS）
for name,u in [("華山 展演","https://www.huashan1914.com/w/huashan1914/exhibition"),
               ("松菸 展演","https://www.songshanculturalpark.org/exhibition"),
               ("北流 活動","https://www.tmc.taipei/show/"),
               ("北美館 展覽","https://www.tfam.museum/Exhibition/Exhibition.aspx?ddlLang=zh-tw"),
               ("北市圖 藝文","https://tpml.gov.taipei/News.aspx?n=3951678DEC0A8461&sms=9D72E82EC16F3E64")]:
    r=get(u)
    if r is not None:
        t=r.text
        print(f"\n### {name} {u}\n  status {r.status_code} len {len(t)}")
        print("  json/api links:",sorted(set(re.findall(r'["\'](\/?[\w\/\-\.]*(?:api|json|rss|ajax)[\w\/\-\.\?=&]*)["\']',t,re.I)))[:15])
        print("  title snippets:",re.findall(r'<h[23][^>]*>\s*([^<]{4,60})',t)[:8])
# data.taipei 搜尋
for q in ["活動","展覽","市集","藝文","行事曆"]:
    try:
        r=requests.post("https://data.taipei/api/v2/frontstage/tpeod/dataset.search",json={"keyword":q,"page":1,"limit":20,"sort":"_score_desc"},headers={**H,"Content-Type":"application/json"},timeout=30)
        print(f"\n=== data.taipei search {q}: {r.status_code}",r.text[:1500])
    except Exception as e: print("ERR",e)
