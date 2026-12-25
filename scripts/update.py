#!/usr/bin/env python3
"""Conservative, bounded public-source scanner. No missing event is deleted."""
import datetime as dt
from concurrent.futures import ThreadPoolExecutor
from collections import defaultdict
import hashlib
import json
import pathlib
import re
import time
import urllib.error
import urllib.request
import urllib.robotparser
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit, urldefrag

BASE = pathlib.Path(__file__).resolve().parents[1] / "data"
AGENT = "NaturmuseenAtlas/2.1 (public museum calendar index)"
MONTHS = {x:i+1 for i,x in enumerate("Januar Februar März April Mai Juni Juli August September Oktober November Dezember".split())}
DATE = r"(\d{1,2})\.\s*("+"|".join(MONTHS)+r")\s*(\d{4})?"
RANGE = re.compile(DATE + r"\s*(?:bis|–|—|-)\s*" + DATE, re.I)
def now(): return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
def load(name): return json.loads((BASE / (name+".json")).read_text())
def write(name,obj):
    dest=BASE/(name+".json"); tmp=dest.with_suffix(".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=2)+"\n"); tmp.replace(dest)
def date(v):
    if not isinstance(v,str): return None
    try: return dt.date.fromisoformat(v[:10]).isoformat()
    except ValueError: return None
def host(url): return (urlsplit(url).hostname or "").lower().removeprefix("www.")
def official(url, base):
    h=host(url); b=host(base)
    return urlsplit(url).scheme=="https" and bool(b) and (h==b or h.endswith("."+b))
def clean(value): return " ".join(value.split())
def norm_title(s): return re.sub(r"[^\w]+","",s.casefold())
def event_key(museum,title,start,kind):
    # Recurring events with the same name but different dates are separate.
    parts=[museum,norm_title(title), "" if kind=="Ausstellung" else (start or "")]
    return hashlib.sha256("|".join(parts).encode()).hexdigest()[:18]
class Document(HTMLParser):
    def __init__(self,html):
        super().__init__(convert_charrefs=True)
        self.scripts=[]; self.blocks=[]; self.links=[]; self.script=None; self.block=None; self.anchor=None
        self.feed(html)
    def handle_starttag(self,tag,attrs):
        attrs=dict(attrs)
        if tag=="script" and attrs.get("type","").lower()=="application/ld+json": self.script=[]
        if tag in ("h1","h2","h3","h4","p","li","time"):
            if self.block: self.end_block()
            self.block=[tag,[]]
        if tag=="a" and attrs.get("href"): self.anchor=[attrs["href"],[]]
    def handle_data(self,d):
        if self.script is not None: self.script.append(d)
        if self.block: self.block[1].append(d)
        if self.anchor: self.anchor[1].append(d)
    def end_block(self):
        tag,parts=self.block; s=clean(" ".join(parts))
        if s: self.blocks.append((tag,s))
        self.block=None
    def handle_endtag(self,tag):
        if tag=="script" and self.script is not None:
            self.scripts.append("".join(self.script)); self.script=None
        if self.block and self.block[0]==tag: self.end_block()
        if tag=="a" and self.anchor:
            self.links.append((self.anchor[0],clean(" ".join(self.anchor[1])))); self.anchor=None
def walk(node):
    if isinstance(node,dict):
        yield node
        for v in node.values(): yield from walk(v)
    elif isinstance(node,list):
        for x in node: yield from walk(x)
def record(m,title,start,end,url,kind,method,stamp,**extra):
    title=clean(title).strip("«»\"")
    if not title or not start or (end and end<start): return None
    return dict(id=event_key(m["id"],title,start,kind),museum_id=m["id"],title=title[:240],start=start,end=end,
        url=url,type=kind,source=method,verified_at=stamp,verification="Automatisch aus offizieller Quelle erkannt; nicht redaktionell geprüft",**extra)
def german(day,month,year):
    try:return dt.date(int(year),MONTHS[month.capitalize()],int(day)).isoformat()
    except (ValueError,KeyError,TypeError):return None
def extract(doc,m,url,stamp):
    out=[]
    for script in doc.scripts:
        try: data=json.loads(script)
        except ValueError: continue
        for item in walk(data):
            types=item.get("@type",[]); types=[types] if isinstance(types,str) else types
            if not isinstance(types,list): continue
            types={str(t).lower().split("/")[-1] for t in types}
            if "newsarticle" in types and not m.get("restrict_discovery"):
                title=item.get("headline") or item.get("name"); a=date(item.get("datePublished"))
                if isinstance(title,str) and a:
                    target=item.get("url"); target=urljoin(url,target) if isinstance(target,str) else url
                    if not official(target,m["url"]): target=url
                    e=record(m,title,a,a,target,"Aktualität","JSON-LD NewsArticle (Publikationsdatum)",stamp)
                    if e:out.append(e)
                continue
            if not (types&{"event","exhibitionevent","educationevent","visualartsevent","festival","childrensevent","theaterevent","eventseries"}):continue
            title=item.get("name"); a=date(item.get("startDate")); b=date(item.get("endDate"))
            if not isinstance(title,str) or not a: continue
            kind="Ausstellung" if "exhibitionevent" in types or "ausstellung" in title.casefold() else "Veranstaltung"
            target=item.get("url"); target=urljoin(url,target) if isinstance(target,str) else url
            if not official(target,m["url"]):target=url
            cancelled=str(item.get("eventStatus","")).endswith("EventCancelled")
            e=record(m,title,a,b or (a if kind=="Veranstaltung" else None),target,kind,"JSON-LD",stamp,cancelled=cancelled)
            if e:out.append(e)
    # Explicit date ranges adjacent to titles on the St.Gallen exhibition page.
    if m["id"]=="sg" and "/sonderausstellungen/" in url:
        heading=None
        for tag,s in doc.blocks:
            if tag.startswith("h"): heading=s
            elif heading and (r:=RANGE.fullmatch(s.strip(" .:"))):
                d1,mo1,y1,d2,mo2,y2=r.groups()
                a=german(d1,mo1,y1 or y2); b=german(d2,mo2,y2 or y1)
                if a and b:
                    e=record(m,heading,a,b,url,"Ausstellung","Offizielle Ausstellungsliste (Datumsbereich)",stamp)
                    if e:out.append(e)
                heading=None
    # UZH garden publishes named exhibition headings and a complete date range
    # immediately underneath; if December precedes February, infer the preceding year.
    if m["id"]=="bg-zh" and "/Ausstellungen.html" in url:
        heading=None
        for tag,s in doc.blocks:
            if tag.startswith("h"):
                heading=re.sub(r'^(?:Fokusausstellung|Sonderausstellung)\s*["«]?','',s,flags=re.I).strip(' "«»') if re.match(r'(Fokusausstellung|Sonderausstellung)',s,re.I) else None
            elif heading and (span:=RANGE.search(s)) and re.match(r'(Fokusausstellung|Sonderausstellung)',s,re.I):
                d1,mo1,y1,d2,mo2,y2=span.groups()
                if y1 or y2:
                    first=int(y1 or y2)
                    if not y1 and MONTHS[mo1.capitalize()]>MONTHS[mo2.capitalize()]:first-=1
                    a=german(d1,mo1,first);b=german(d2,mo2,y2 or y1)
                    e=record(m,heading,a,b,url,"Ausstellung","Offizielle botanische Ausstellungsliste",stamp)
                    if e:out.append(e)
                heading=None
    # Urnäsch has a single special-exhibition page, with a numeric full range.
    if m["id"]=="urnaesch" and ("/sonderausstellung" in url):
        rx=re.compile(r"(\d{1,2})\.(\d{1,2})\.(\d{4})\s*[–—-]\s*(\d{1,2})\.(\d{1,2})\.(\d{4})")
        heading=None
        for tag,s in doc.blocks:
            if tag.startswith("h") and "wildtiere und jagd erleben" in s.casefold():
                heading="Wild. Wald. Wir. – Wildtiere und Jagd erleben"
            if heading and (span:=rx.search(s)):
                try:
                    d1,mo1,y1,d2,mo2,y2=map(int,span.groups())
                    a=dt.date(y1,mo1,d1).isoformat();b=dt.date(y2,mo2,d2).isoformat()
                    e=record(m,heading,a,b,url,"Ausstellung","Offizielle Sonderausstellung",stamp)
                    if e:out.append(e)
                except ValueError:pass
                heading=None
    # Thurgau agenda lists a full calendar date immediately before an event heading.
    if m["id"]=="tg" and "/veranstaltungen.html/" in url:
        pending=None
        for tag,s in doc.blocks:
            match=re.match(DATE+r"\s*(?:,|–|—|$)",s,re.I)
            if match and match.group(3):
                pending=(german(*match.groups()), german(*match.groups()))
                if (span:=RANGE.search(s)):
                    d1,mo1,y1,d2,mo2,y2=span.groups(); pending=(german(d1,mo1,y1 or y2),german(d2,mo2,y2 or y1))
                continue
            if pending and tag in ("h2","h3"):
                e=record(m,s,pending[0],pending[1],url,"Veranstaltung","Offizielle Agenda (Datum und Titel)",stamp)
                if e:out.append(e)
                pending=None
    return [e for e in out if e]
class SameSiteRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        if not official(newurl,req.full_url):raise ValueError("Weiterleitung ausserhalb der offiziellen Domain")
        return super().redirect_request(req,fp,code,msg,headers,newurl)
OPENER=urllib.request.build_opener(SameSiteRedirect())
ROBOTS={}
def fetch(url,check_robots=True):
    if urlsplit(url).scheme!="https": raise ValueError("Nur HTTPS-Quellen")
    if check_robots:
        origin="https://"+urlsplit(url).netloc
        if origin not in ROBOTS:
            parser=urllib.robotparser.RobotFileParser()
            try:
                _,txt=fetch(origin+"/robots.txt",False)
                parser.parse(txt.splitlines())
            except urllib.error.HTTPError as e:
                if e.code not in (404,410):raise
                parser.parse([])
            ROBOTS[origin]=parser
        if not ROBOTS[origin].can_fetch("NaturmuseenAtlas",url):raise ValueError("robots.txt erlaubt diesen Abruf nicht")
    with OPENER.open(urllib.request.Request(url,headers={"User-Agent":AGENT}),timeout=10) as f:
        if check_robots and "html" not in f.headers.get("Content-Type","").lower():raise ValueError("Kein HTML")
        return f.geturl(),f.read(2_000_000).decode(f.headers.get_content_charset() or "utf-8","replace")
def candidates(doc,url,m):
    terms=re.compile("sonderausstell|ausstellungen|expositions?|mostre|exhibition|veranstalt|agenda|event|programm|calendrier|calendario|aktuelles|actualit|news|notizie",re.I)
    items=[]
    for href,text in doc.links:
        target=urldefrag(urljoin(url,href))[0]
        if (official(target,m["url"]) and target!=url and not re.search(r"\.(pdf|jpe?g|png|zip)(\?|$)",target,re.I)
            and terms.search(text+" "+urlsplit(target).path) and target not in items):
            items.append(target)
    return items[:3]
def snapshot(museums,events,status,changes):
    write("snapshot",dict(museums=museums,events=events,status=status,changes=changes,coverage=load("coverage")))
def merge(old,event,changes,stamp):
    # Match previously imported entries by title and date as well as key.
    key=event["id"]; previous=old.get(key)
    if previous is None:
        for k,v in old.items():
            if v["museum_id"]==event["museum_id"] and norm_title(v["title"])==norm_title(event["title"]) and v["start"]==event["start"]:
                key=k; previous=v; break
    event["id"]=key
    if previous is None: typ="new"
    elif any(previous.get(k)!=event.get(k) for k in ("title","start","end","cancelled","url")):typ="changed"
    else:typ=None
    if typ:changes.append(dict(at=stamp,type=typ,event_id=key,museum_id=event["museum_id"],title=event["title"],before={k:previous.get(k) for k in ("start","end","cancelled")} if previous else None,after={k:event.get(k) for k in ("start","end","cancelled")}))
    old[key]=event
def scan_museum(m,stamp,previous):
    queue=list(dict.fromkeys(m.get("sources",[])+[m["url"]])); visited=set(); source_status=[]; found={}
    while queue and len(visited)<5:
        url=queue.pop(0)
        if url in visited or not official(url,m["url"]):continue
        visited.add(url); item={"url":url,"checked_at":stamp,"found":0,"status":"error"}
        try:
            final,html=fetch(url); doc=Document(html)
            hits=extract(doc,m,final,stamp); item.update(status="reachable",found=len(hits))
            for e in hits: found[e["id"]]=e
            if len(visited)==1 and not m.get("restrict_discovery"):queue.extend(candidates(doc,final,m))
        except (urllib.error.URLError,OSError,ValueError,UnicodeError) as e:item["note"]=str(e)[:220]
        source_status.append(item); time.sleep(.4)
    success=sum(x["status"]=="reachable" for x in source_status); errors=len(source_status)-success
    state="structured_data_found" if found else "page_reachable_no_structured_events" if success else "error"
    note=("Teilweise ausgelesen; Vollständigkeit nicht garantiert" if found else "Keine Termine maschinell erkannt; manuelle Prüfung nötig" if success else "Keine Quelle erfolgreich erreicht")
    if errors: note+=f"; {errors} Quellenfehler"
    status=dict(id=m["id"],name=m["name"],url=m["url"],checked_at=stamp,last_success=stamp if success else previous.get(m["id"],{}).get("last_success"),status=state,found=len(found),note=note,sources=source_status)
    print(m["name"],state,len(found),flush=True)
    return status,list(found.values())

def grouped_scan(museums,stamp,previous):
    # One worker per host group: shared institutional sites are not hit concurrently.
    groups=defaultdict(list)
    for m in museums:
        if m.get("enabled",True) and m.get("source_kind")!="directory":groups[host(m["url"])].append(m)
    def work(group):return [scan_museum(m,stamp,previous) for m in group]
    with ThreadPoolExecutor(max_workers=8) as pool:
        return [pair for group in pool.map(work,groups.values()) for pair in group]

def registry_check(museums,coverage,previous,stamp):
    urls=set(s["url"] for s in coverage["sources"])
    for m in museums:
        if m.get("source_kind")=="directory":
            urls.update(m.get("registry_sources",[]));urls.add(m["url"])
    old={s["url"]:s for s in previous.get("sources",[])}
    def check(url):
        entry={"url":url,"checked_at":stamp,"status":"error","last_success":old.get(url,{}).get("last_success"),"digest":old.get(url,{}).get("digest")}
        try:
            _,html=fetch(url);doc=Document(html)
            # Hash link text and paths, not volatile render IDs or the full HTML.
            links=sorted(set(clean(t) for _,t in doc.links if t))
            digest=hashlib.sha256("\n".join(links).encode()).hexdigest()
            entry.update(status="reachable",last_success=stamp,digest=digest,changed=bool(entry["digest"] and entry["digest"]!=digest))
        except (urllib.error.URLError,OSError,ValueError,UnicodeError) as e:entry["note"]=str(e)[:220]
        time.sleep(.4)
        return entry
    groups=defaultdict(list)
    for url in sorted(urls):groups[host(url)].append(url)
    with ThreadPoolExecutor(max_workers=6) as pool:
        checks=[result for group in pool.map(lambda urls:[check(u) for u in urls],groups.values()) for result in group]
    return {"sources":checks,"note":"Änderungen sind ein Prüfsignal, kein automatisch bestätigter Neueintrag."}

def main():
    stamp=now(); museums=load("museums"); old={x["id"]:x for x in load("events")}; changes=load("changes"); statuses=[]
    prev_status=load("status"); previous={s["id"]:s for s in prev_status.get("museums",[])}
    for status,hits in grouped_scan(museums,stamp,previous):
        statuses.append(status)
        for event in hits:merge(old,event,changes,stamp)
    registry=registry_check(museums,load("coverage"),prev_status.get("registry",{}),stamp)
    checks={s["url"]:s for s in registry["sources"]}
    for m in museums:
        if not m.get("enabled",True) or m.get("source_kind")!="directory":continue
        sources=[checks[u] for u in dict.fromkeys(m.get("registry_sources",[])+[m["url"]]) if u in checks]
        success=any(s["status"]=="reachable" for s in sources)
        statuses.append(dict(id=m["id"],name=m["name"],url=m["url"],checked_at=stamp,last_success=stamp if success else previous.get(m["id"],{}).get("last_success"),status="directory_only",found=0,note="Verzeichnis geprüft; keine eindeutige Betreiber-Terminquelle eingerichtet.",sources=sources))
    # Record source changes separately from events; no automatic deletion or false addition.
    for r in registry["sources"]:
        if r.get("changed"):changes.append(dict(at=stamp,type="registry_changed",url=r["url"],title="Registerquelle verändert – Zuordnung prüfen"))
    events=sorted(old.values(),key=lambda e:(e.get("start") or "",e["title"]))
    summary=dict(registered=len(museums),checked=sum(s["status"]!="directory_only" for s in statuses),directory_checked=sum(s["status"]=="directory_only" for s in statuses),unconfigured=sum(m.get("source_kind")=="directory" for m in museums),structured=sum(s["status"]=="structured_data_found" for s in statuses),needs_review=sum(s["status"]=="page_reachable_no_structured_events" for s in statuses),errors=sum(s["status"]=="error" for s in statuses),events=len(events))
    status=dict(last_run=stamp,museums=statuses,summary=summary,registry=registry)
    changes=changes[-1000:]
    write("events",events);write("status",status);write("changes",changes);snapshot(museums,events,status,changes)
    print(json.dumps(summary,ensure_ascii=False),flush=True)
if __name__=="__main__":main()
