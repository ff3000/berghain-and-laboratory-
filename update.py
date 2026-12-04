import re, hashlib, requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
from bs4 import BeautifulSoup
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
from icalendar import Calendar, Event
from pathlib import Path
from urllib.parse import urljoin

zone=ZoneInfo("Europe/Berlin")
date=re.compile(r"\b\d{2}\.\d{2}\.\d{4}\b")
clock=re.compile(r"\b\d{1,2}:\d{2}\b")
def gear_events(page, url):
    months = "Januar Februar März April Mai Juni Juli August September Oktober November Dezember".split()
    pattern = re.compile(r"(\d{1,2})\.\s+([A-Za-zÄÖÜäöü]+)\s+(\d{4})\s*\|\s*(\d{1,2}:\d{2})")
    visited = set()
    while url not in visited:
        visited.add(url)
        for h in page.find_all("h2"):
            title = h.get_text(" ", strip=True)
            if not title or title.upper() == "CLOSED": continue
            for node in h.next_elements:
                if getattr(node, "name", None) == "h2": break
                if not isinstance(node, str): continue
                m = pattern.search(node)
                if not m: continue
                if m.group(2) not in months: break
                start = datetime.strptime(f"{m.group(1)}.{months.index(m.group(2))+1}.{m.group(3)} {m.group(4)}", "%d.%m.%Y %H:%M").replace(tzinfo=zone)
                if start >= datetime.now(zone):
                    yield title, start, url
                break
        next_link = next((a for a in page.find_all("a", href=True) if a.get_text(" ", strip=True).startswith("Weiter")), None)
        if not next_link: break
        url = urljoin(url, next_link["href"])
        if url in visited: break
        response = requests.get(url, timeout=30)
        response.raise_for_status()
        page = BeautifulSoup(response.text, "html.parser")

def generate(name,color,filename,url,lab=False):
    with requests.Session() as session:
        session.mount('https://', HTTPAdapter(max_retries=Retry(total=3, backoff_factor=2, status_forcelist=[429, 500, 502, 503, 504])))
        response=session.get(url,timeout=45)
    response.raise_for_status()
    page=BeautifulSoup(response.text,"html.parser")
    cal=Calendar()
    for k,v in {"prodid":"-//Club calendars//DE","version":"2.0","X-WR-CALNAME":name,"X-APPLE-CALENDAR-COLOR":color,"COLOR":color,"X-WR-TIMEZONE":"Europe/Berlin"}.items(): cal.add(k,v)
    seen=set()
    if lab:
        for title, start, source in gear_events(page, url):
            uid=hashlib.sha256((name+start.isoformat()+title).encode()).hexdigest()+"@club-calendar"
            if uid in seen: continue
            seen.add(uid)
            e=Event()
            e.add('uid',uid); e.add('summary',title); e.add('dtstart',start.astimezone(timezone.utc)); e.add('dtstamp',start.astimezone(timezone.utc))
            e.add('url',source); e.add('location',name+', Berlin'); e.add('transp','TRANSPARENT')
            cal.add_component(e)
    for a in ([] if lab else page.find_all("a")):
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
configs = [
    ("Berghain","#858585","berghain.ics","https://www.berghain.berlin/en/program/",False),
    ("Lab.oratory","#FFFFF0","laboratory.ics","https://in-gear.de/locations/berlin-lab-oratory/",True),
]
successes = 0
for config in configs:
    try:
        filename, data = generate(*config)
        target = Path(filename)
        temp = target.with_suffix(".ics.tmp")
        temp.write_bytes(data)
        temp.replace(target)
        successes += 1
    except (requests.RequestException, RuntimeError, OSError) as exc:
        print(f"::warning::{config[0]}: {exc}; existing calendar retained")
if not successes:
    raise SystemExit("Neither calendar could be updated")
