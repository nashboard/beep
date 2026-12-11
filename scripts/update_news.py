import concurrent.futures, datetime as dt, json, re, html, pathlib, urllib.request, xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from urllib.parse import urljoin, urlparse
ROOT=pathlib.Path(__file__).resolve().parents[1]
FEEDS=[('America','NPR','https://feeds.npr.org/1001/rss.xml'),('America','CBS News','https://www.cbsnews.com/latest/rss/politics'),('Culture','Variety','https://variety.com/feed/'),('Culture','Hollywood Reporter','https://www.hollywoodreporter.com/feed/'),('Music','Pitchfork','https://pitchfork.com/feed/feed-news/rss'),('Music','Billboard','https://www.billboard.com/feed/'),('Internet','The Verge','https://www.theverge.com/rss/index.xml'),('Tech','TechCrunch','https://techcrunch.com/feed/'),('World','BBC','https://feeds.bbci.co.uk/news/world/rss.xml')]
NOW=dt.datetime.now(dt.timezone.utc)
def get(url):
    with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'BeepReader/1.0 (public RSS reader)'}),timeout=15) as r: return r.read(2000000)
def clean(s): return re.sub(r'\s+',' ',html.unescape(re.sub('<[^>]+>',' ',s or ''))).strip()
def valid(u): return u if urlparse(u).scheme in ('http','https') else ''
def local(e): return e.tag.split('}')[-1]
def field(e,*names):
    for n in names:
        for c in e:
            if local(c)==n and c.text: return c.text
    return ''
def parse(feed):
    cat,source,url=feed
    try: root=ET.fromstring(get(url))
    except Exception as e: print(source,e); return []
    out=[]
    for item in [e for e in root.iter() if local(e) in ('item','entry')][:25]:
        title=clean(field(item,'title')); link=field(item,'link')
        if not link: link=next((c.get('href','') for c in item if local(c)=='link' and c.get('rel','alternate')=='alternate'),'')
        raw=field(item,'pubDate','published','updated','date')
        try:
            try: date=parsedate_to_datetime(raw)
            except Exception: date=dt.datetime.fromisoformat(raw.replace('Z','+00:00'))
            if not date.tzinfo: date=date.replace(tzinfo=dt.timezone.utc)
        except Exception: continue
        if not title or not valid(link) or not -3600 <= (NOW-date).total_seconds() <= 72*3600: continue
        image=''
        for c in item.iter():
            if local(c) in ('thumbnail','content','enclosure') and (local(c)=='thumbnail' or c.get('medium')=='image' or c.get('type','').startswith('image/')):
                image=valid(c.get('url','')); 
                if image: break
        desc=clean(field(item,'description','summary','content'))
        if not image:
            m=re.search(r'<img[^>]+src=[\"\']([^\"\']+)',field(item,'description','summary','content'),re.I)
            if m: image=valid(html.unescape(m.group(1)))
        out.append(dict(category=cat,source=source,title=title,url=link,date=date.isoformat(),description=desc[:350],image=image,take='',illustrative=False))
    return out
class Meta(HTMLParser):
    def __init__(self): super().__init__(); self.image=''
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if tag=='meta' and (a.get('property')=='og:image' or a.get('name')=='twitter:image') and not self.image: self.image=a.get('content','')
def photo(s):
    if not s['image']:
        try:
            p=Meta(); p.feed(get(s['url']).decode('utf-8','replace')); s['image']=valid(urljoin(s['url'],p.image)) if p.image else ''
        except Exception: pass
    return s
with concurrent.futures.ThreadPoolExecutor(max_workers=9) as pool: rows=sum(pool.map(parse,FEEDS),[])
rows.sort(key=lambda s:s['date'],reverse=True)
unique=[]; seen=set()
for s in rows:
    key=re.sub(r'\W+','',s['title'].lower())
    if key in seen or s['url'] in seen: continue
    seen.update([key,s['url']]); unique.append(s)
if not unique: raise SystemExit('No fresh stories; retaining previous feed')
selected=[]
for cat in ('America','Culture','Music','Internet','Tech','World'):
    selected.extend([s for s in unique if s['category']==cat][: (2 if cat in ('America','Culture','Music') else 1)])
for s in unique:
    if len(selected)>=10: break
    if s not in selected: selected.append(s)
selected.sort(key=lambda s:s['date'],reverse=True)
with concurrent.futures.ThreadPoolExecutor(max_workers=10) as pool: selected=list(pool.map(photo,selected))
(ROOT/'news.json').write_text(json.dumps({'updated':NOW.isoformat(),'stories':selected},ensure_ascii=False,indent=2))
print('Published',len(selected),'stories')
