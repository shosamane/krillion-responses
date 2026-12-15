"""python3 krillion.py YYYY-MM-DD [snapshot.txt]
Input file: compact today JSON, newline, compact popularity JSON.
Without a file, request both public documents where permitted.
"""
import csv,io,json,sys,zipfile,hashlib,urllib.request
from datetime import datetime,timezone,date
from zoneinfo import ZoneInfo
from pathlib import Path
def unique(pairs):
    d=dict(pairs)
    if len(d)!=len(pairs): raise ValueError('duplicate JSON key')
    return d
def check(ok):
    if not ok: raise ValueError('snapshot validation failed')
day=date.fromisoformat(sys.argv[1]).isoformat()
urls=['https://krillion.io/api/today','https://krillion.io/api/answer-popularity?date='+day]
if len(sys.argv)>2:
    a,b=Path(sys.argv[2]).read_bytes().strip().split(b'\n',1)
    retrieved=None
else:
    def fetch(url):
        with urllib.request.urlopen(url,timeout=20) as r: return r.read()
    b=fetch(urls[1])
    retrieved=datetime.now(timezone.utc).isoformat()
    a=fetch(urls[0])
t,p=[json.loads(x,object_pairs_hook=unique) for x in (a,b)]
stamp=datetime.fromisoformat(p['asOf'].replace('Z','+00:00'))
et=stamp.astimezone(ZoneInfo('America/New_York'))
check(stamp.tzinfo and t['date']==p['date']==day==et.date().isoformat())
questions={q['id']:q['text'] for q in t['prompts']}
maps=p['prompts']
check(len(t['prompts'])==len(questions)==7 and set(questions)==set(maps))
out=io.StringIO(newline='')
w=csv.writer(out)
w.writerow('date dive prompt_id prompt answer count prompt_total share as_of'.split())
summary={}
for k,q in questions.items():
    m=maps[k]
    check(q and m and all(type(v)==int and v>=0 for v in m.values()))
    n=sum(m.values())
    check(n>0)
    summary[k]=[len(m),n,list(m.values()).count(1)]
    for answer,v in m.items(): w.writerow([day,t['dayNumber'],k,q,answer,v,n,v/n,p['asOf']])
files={'today.json':a,'popularity.json':b,'answers.csv':out.getvalue().encode()}
meta=dict(sources=urls,as_of_et=et.isoformat(),retrieved_utc=retrieved,columns=['rows','submissions','singletons'],prompts=summary,sha256={k:hashlib.sha256(v).hexdigest() for k,v in files.items()})
files['manifest.json']=json.dumps(meta,indent=2).encode()
name=f'krillion_{day}_{et:%H%M%S}_ET.zip'
with zipfile.ZipFile(name,'x',zipfile.ZIP_DEFLATED) as z:
    for k,v in files.items(): z.writestr(k,v)
with zipfile.ZipFile(name) as z:
    check(all(z.read(k)==v for k,v in files.items()))
    seen={k:{} for k in maps}
    for r in csv.DictReader(io.StringIO(z.read('answers.csv').decode(),newline='')):
        k=r['prompt_id']
        check(r['answer'] not in seen[k] and r['prompt']==questions[k] and int(r['prompt_total'])==summary[k][1] and float(r['share'])==int(r['count'])/summary[k][1])
        seen[k][r['answer']]=int(r['count'])
    check(seen==maps)
print(name,summary,list(map(sum,zip(*summary.values()))))
