#!/usr/bin/env python3
"""Conservative, bounded public-source scanner. No missing event is deleted."""
import datetime as dt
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
AGENT = "NaturmuseenAtlas/2.0 (public museum calendar index)"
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
    terms=re.compile("sonderausstell|expositions?|mostre|exhibition|veranstalt|agenda|event|programm|calendrier|calendario",re.I)
    items=[]
    for href,text in doc.links:
        target=urldefrag(urljoin(url,href))[0]
        if (official(target,m["url"]) and target!=url and not re.search(r"\.(pdf|jpe?g|png|zip)(\?|$)",target,re.I)
            and terms.search(text+" "+urlsplit(target).path) and target not in items):
            items.append(target)
    return items[:3]
def snapshot(museums,events,status,changes):
    write("snapshot",dict(museums=museums,events=events,status=status,changes=changes))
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
def main():
    stamp=now(); museums=load("museums"); old={x["id"]:x for x in load("events")}; changes=load("changes"); statuses=[]
    previous={s["id"]:s for s in load("status").get("museums",[])}
    for m in museums:
        if not m.get("enabled",True):continue
        queue=list(dict.fromkeys(m.get("sources",[])+[m["url"]])); visited=set(); source_status=[]; found={}
        while queue and len(visited)<5:
            url=queue.pop(0)
            if url in visited or not official(url,m["url"]):continue
            visited.add(url); item={"url":url,"checked_at":stamp,"found":0,"status":"error"}
            try:
                final,html=fetch(url); doc=Document(html)
                hits=extract(doc,m,final,stamp); item.update(status="reachable",found=len(hits))
                for e in hits: found[e["id"]]=e
                if len(visited)==1:queue.extend(candidates(doc,final,m))
            except (urllib.error.URLError,OSError,ValueError,UnicodeError) as e:item["note"]=str(e)[:220]
            source_status.append(item); time.sleep(.4)
        for e in found.values(): merge(old,e,changes,stamp)
        success=sum(x["status"]=="reachable" for x in source_status); errors=len(source_status)-success
        state="structured_data_found" if found else "page_reachable_no_structured_events" if success else "error"
        note=("Teilweise ausgelesen; Vollständigkeit nicht garantiert" if found else "Keine Termine maschinell erkannt; manuelle Prüfung nötig" if success else "Keine Quelle erfolgreich erreicht")
        if errors: note+=f"; {errors} Quellenfehler"
        statuses.append(dict(id=m["id"],name=m["name"],url=m["url"],checked_at=stamp,last_success=stamp if success else previous.get(m["id"],{}).get("last_success"),status=state,found=len(found),note=note,sources=source_status))
        print(m["name"],state,len(found),flush=True)
    events=sorted(old.values(),key=lambda e:(e.get("start") or "",e["title"]))
    summary=dict(registered=len(museums),checked=len(statuses),structured=sum(s["status"]=="structured_data_found" for s in statuses),needs_review=sum(s["status"]=="page_reachable_no_structured_events" for s in statuses),errors=sum(s["status"]=="error" for s in statuses),events=len(events))
    status=dict(last_run=stamp,museums=statuses,summary=summary)
    changes=changes[-1000:]
    write("events",events);write("status",status);write("changes",changes);snapshot(museums,events,status,changes)
    print(json.dumps(summary,ensure_ascii=False),flush=True)
if __name__=="__main__":main()
