"""第二輪探測：文化部全類別的雙北筆數、華山/北流/松菸/北美館網頁結構。"""
import re, json, collections, requests
H={"User-Agent":"Mozilla/5.0 (taipei-events probe)"}
def get(u,**k):
    try: return requests.get(u,headers=H,timeout=40,**k)
    except Exception as e: print("ERR",u,e)
# 1) 文化部 category=all：雙北各類別筆數
r=get("https://cloud.culture.tw/frontsite/trans/SearchShowAction.do?method=doFindTypeJ&category=all")
rows=r.json(); c=collections.Counter(); ex={}
for x in rows:
    loc=" ".join((s.get("location","") or "")+(s.get("locationName","") or "") for s in x.get("showInfo",[]))
    if re.search(r"臺北|台北|新北",loc):
        c[x["category"]]+=1; ex.setdefault(x["category"],x["title"])
print("文化部 all 總數",len(rows),"雙北",sum(c.values()))
for k,v in sorted(c.items(),key=lambda t:-t[1]): print("  類別",k,v,ex[k])
# 2) 網頁結構片段
def snip(name,u,pat,n=3,w=700):
    r=get(u)
    if not r: return
    t=r.text; print(f"\n### {name} {r.status_code} {len(t)}")
    for m in list(re.finditer(pat,t))[:n]:
        print("  ...",re.sub(r"\s+"," ",t[max(0,m.start()-200):m.start()+w]))
snip("華山","https://www.huashan1914.com/w/huashan1914/exhibition","市集",2)
snip("北流","https://www.tmc.taipei/show/","AKMU",1,1200)
r=get("https://www.songshanculturalpark.org/exhibition")
if r:
    print("\n### 松菸 html head",re.sub(r"\s+"," ",r.text[:1500]))
    print("  scripts",re.findall(r'src="([^"]+\.js[^"]*)"',r.text)[:10])
for u in ["https://www.songshanculturalpark.org/api/exhibition","https://www.songshanculturalpark.org/api/exhibitions?lang=zh"]:
    rr=get(u); print(" ",u,rr.status_code if rr else None,(rr.text[:300] if rr else ""))
snip("北美館 RSS","https://www.tfam.museum/template/RSS.aspx","<item",2,600)
r=get("https://www.tfam.museum/Exhibition/Exhibition.aspx?ddlLang=zh-tw")
if r: print("  tfam 當期:",re.findall(r'<a[^>]+href="([^"]*ExhibitionDetail[^"]*)"[^>]*>',r.text)[:5])
# 3) data.taipei 搜尋（換參數試）
for body in [{"q":"藝文活動"},{"keyword":"藝文活動","filters":{}},{"query":"藝文活動"}]:
    try:
        rr=requests.post("https://data.taipei/api/v2/frontstage/tpeod/dataset.search",json={**body,"page":1,"limit":10},headers=H,timeout=30)
        res=rr.json()["payload"]
        print("\n data.taipei",body,res.get("search_count"),[ (x["title"],x["pid"],x.get("org_name")) for x in res["search_result"][:10]])
    except Exception as e: print("ERR",e)
rr=get("https://data.taipei/api/frontstage/tpeod/dataset.search?q=%E8%97%9D%E6%96%87%E6%B4%BB%E5%8B%95&page=1&limit=10")
print("GET search",rr.status_code if rr else None,rr.text[:800] if rr else "")
