import re, hashlib, requests
from bs4 import BeautifulSoup
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
from icalendar import Calendar, Event
from pathlib import Path
from urllib.parse import urljoin

zone=ZoneInfo("Europe/Berlin")
date=re.compile(r"\b\d{2}\.\d{2}\.\d{4}\b")
clock=re.compile(r"\b\d{1,2}:\d{2}\b")
def generate(name,color,filename,url,lab=False):
    response=requests.get(url,timeout=45)
    response.raise_for_status()
    page=BeautifulSoup(response.text,"html.parser")
    cal=Calendar()
    for k,v in {"prodid":"-//Club calendars//DE","version":"2.0","X-WR-CALNAME":name,"X-APPLE-CALENDAR-COLOR":color,"COLOR":color,"X-WR-TIMEZONE":"Europe/Berlin"}.items(): cal.add(k,v)
    seen=set()
    for a in page.find_all("a"):
        title=a.get_text(" ",strip=True)
        if not title: continue
        if lab:
            if title.upper()!=title or title=="CLOSED" or not re.search("[A-Z]",title): continue
            node=a
            while node is not None:
                txt=node.get_text(" ",strip=True)
                if date.search(txt): break
                node=node.parent
            if node is None or len(date.findall(txt))!=1: continue
            if date.search(title): continue
        else:
            txt=title
            m=re.search(r"start\s+(\d{1,2}:\d{2})\s+(.+)",txt,re.I)
            if not m or not date.search(txt): continue
            heading=a.find(["h1","h2","h3","h4"])
            title=heading.get_text(" ",strip=True) if heading else re.split(r"\s+(?:Berghain|Panorama Bar|Säule|Halle|Kantine)(?:\s|$)",m.group(2),maxsplit=1)[0]
        d=date.search(txt)
        if not d: continue
        t=clock.search(txt[d.end():]) if lab else m
        if not t: continue
        try: start=datetime.strptime(d.group()+" "+(t.group() if lab else t.group(1)),"%d.%m.%Y %H:%M").replace(tzinfo=zone)
        except ValueError: continue
        uid=hashlib.sha256((name+start.isoformat()+title).encode()).hexdigest()+"@club-calendar"
        if uid in seen: continue
        seen.add(uid)
        e=Event()
        e.add("uid",uid); e.add("summary",title); e.add("dtstart",start.astimezone(timezone.utc)); e.add("dtstamp",start.astimezone(timezone.utc))
        e.add("description",txt); e.add("url",urljoin(url,a.get("href") or "")); e.add("location",name+", Berlin"); e.add("transp","TRANSPARENT")
        cal.add_component(e)
    if not seen: raise RuntimeError("No events parsed: "+name)
    print(name,len(seen))
    return filename,cal.to_ical()
results=[generate("Berghain","#858585","berghain.ics","https://www.berghain.berlin/en/program/"),generate("Lab.oratory","#FFFFF0","laboratory.ics","https://www.lab-oratory.de/",True)]
for filename,data in results: Path(filename).write_bytes(data)
