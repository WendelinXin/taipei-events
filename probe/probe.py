"""第三輪：華山/北流/松菸 是否有日期可抓。"""
import re, requests
H={"User-Agent":"Mozilla/5.0 (taipei-events probe)"}
def clean(s): return re.sub(r"\s+"," ",re.sub(r"<[^>]+>"," ",s))
t=requests.get("https://www.huashan1914.com/w/huashan1914/exhibition",headers=H,timeout=40).text
i=t.find('page-exhi__top'); print("華山 list:",clean(t[i:i+5000])[:1800])
print("華山 dates:",re.findall(r"20\d\d[./-]\d\d?[./-]\d\d?",t)[:20], "nuxt" , "__NUXT" in t)
t=requests.get("https://www.tmc.taipei/show/",headers=H,timeout=40).text
i=t.find('AKMU2027'); print("\n北流 card:",clean(t[i:i+2500])[:700])
t=requests.get("https://www.songshanculturalpark.org/exhibition",headers=H,timeout=40).text
print("\n松菸 body:",clean(t[t.find('<body'):])[:1500]); print(" ajax:",re.findall(r"(?:url|\$\.(?:get|post|ajax))\s*[:(]\s*['\"]([^'\"]+)",t)[:10])
