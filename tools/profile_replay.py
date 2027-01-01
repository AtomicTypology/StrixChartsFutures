"""Render the saved one-minute replay without invoking a strategy."""
import csv
from datetime import datetime, timedelta
import json
import math
import sys
from collections import defaultdict
from pathlib import Path

from build_sessions import levels, add_archive, build

root = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(root))
from app.agents.day_shape import profile

folder = root / 'docs/replays/results/2026-12-31/d35'
with (folder / 'daily.csv').open() as stream:
    daily = {r['day']: r for r in csv.DictReader(stream)}
with (folder / 'summary.csv').open() as stream:
    totals = {r['version']: r for r in csv.DictReader(stream)}
data = {day: {} for day in sorted(daily, reverse=True)}
for key in ('D+A', 'baseline', 'A', 'D'):
    saved = json.loads((folder / f'{key}.json').read_text())
    signals = None if key == 'baseline' else json.loads((folder / f'{key}-signals.json').read_text())
    if (len(data) != 35 or set(data) != {r[0] for r in saved['daily']}
            or len(saved['fills']) != int(totals[key]['fills'])
            or sum(round(t['net'] * 100) for t in saved['fills']) != round(float(totals[key]['net']) * 100)):
        raise ValueError(f"Run totals disagree for {key}")
    add_archive(data, saved, daily, key, signals)


def rows(path, day, start_time="09:30", end_time="16:00", count=390):
    start = datetime.fromisoformat(day+' '+start_time)
    with path.open() as f:
        regular = [r for r in csv.DictReader(f)
                   if day+' '+start_time <= (r.get('time') or r.get('et')) < day+' '+end_time]
    if len(regular)!=count:
        raise ValueError(f"Incomplete bars in {path}")
    for i, r in enumerate(regular):
        if (r.get('time') or r.get('et'))[:16] != (start+timedelta(minutes=i)).strftime('%Y-%m-%d %H:%M'):
            raise ValueError(f"Unaligned minute {i} in {path}")
    return [[float(r[k]) for k in ('o','h','l','c')] + [float(r.get('volume') or r['v'])]
            for r in regular]


def references(day, bars):
    if (root / f'docs/replays/snapshots/rook_state_{day}.json').exists():
        return build(root,day,True)['day_levels']
    folder = root / 'data/ticks_1m'
    previous = max(p.stem for p in folder.glob('????-??-??.csv') if p.stem < day)
    prior = profile([(h,l,v) for _,h,l,_,v in rows(folder / (previous+'.csv'),previous)],None)
    with (folder / (day+'.csv')).open() as f:
        overnight = [r for r in csv.DictReader(f) if r['time'] < day+' 09:30']
    pre = [r for r in overnight if r['time'] >= day+' 06:00']
    def bounds(rs):
        return [max(float(r['h']) for r in rs),min(float(r['l']) for r in rs)]
    return [prior['vah'],prior['poc'],prior['val'],*bounds(overnight),None,*bounds(pre),bars[0][0]]


for day, session in data.items():
    bars = rows(root / f'data/ticks_1m/{day}.csv', day)
    session['pre'] = rows(root / f'data/ticks_1m/{day}.csv', day, '08:30', '09:30', 60)
    session.update(b=bars, ref=references(day,bars), markets={})
    for market in ('NQ','YM'):
        other = rows(root / f'data/market_bars_1m/{market}/{day}.csv', day)
        if len(other)==390:
            session['markets'][market] = [other[0][0]] + [r[3] for r in other]

source = root / 'docs/replays/results/2026-12-30/day-walk/Rook-Aug12.html'
aug = json.JSONDecoder().raw_decode(source.read_text().split('const {s,a,b,prior}=')[1])[0]
p = aug['prior']
events = []
for f in aug['a']['fills']:
    info = dict(side='long' if f['side']==1 else 'short', setup=f['family'])
    events.extend([dict(info,decision='ENTRY',time=f['time']+':00',price=f['entry'],quantity=f['quantity'],stop=f['stop']),
                   dict(info,decision='EXIT',time=f['exit_time']+':00',price=f['exit_price'],net=f['net'],reason=f['why'])])
for d in aug['a']['decisions']:
    if d['status']!='filled':
        events.append(dict(decision='SKIP',time=d['time']+':00',reason=d['status'],side=d['side'].lower(),setup=d['family']))
data['2026-08-12']=dict(b=[r['prev'] for r in aug['s'][1:]],combined=sorted(events,key=lambda e:e['time']),
                        ref=[p['prior_vah'],p['prior_poc'],p['prior_val'],p['ONH'],p['ONL'],None,p['PMH'],p['PML'],aug['s'][1]['prev'][0]],markets={})

# Extend the August walkthrough with bars from its original archive.
archive = root / 'docs/replays/results/2026-12-29/rook-cloud/ROOK-2026-12-26-research/aug/all.csv'
with archive.open() as stream:
    minutes = [(t, list(map(float, values))) for d,t,*values in csv.reader(stream)
               if d=='2026-08-12' and '08:30' <= t < '16:00']
expected = [f'{m//60:02}:{m%60:02}' for m in range(510,960)]
if [t for t,_ in minutes] != expected:
    raise ValueError('August timeline is incomplete')
aug_day = data['2026-08-12']
full = [bar for _,bar in minutes]
if full[60:60+len(aug_day['b'])] != aug_day['b']:
    raise ValueError('August source differs from walkthrough')
aug_day.update(pre=full[:60], b=full[60:])

for day, s in data.items():
    s['gamma']=levels(root,day)
    history=[]
    bins=defaultdict(float)
    volume=pv=0
    s['states']=[{}]
    for i,(_,h,l,c,v) in enumerate(s['b'],1):
        history.append((h,l,v))
        volume+=v
        pv+=(h+l+c)*v/3
        if h==l:
            bins[math.floor(l)]+=v
        else:
            for k in range(math.floor(l),math.ceil(h)):
                bins[k]+=v*(min(k+1,h)-max(k,l))/(h-l)
        lo=hi=peak=max(sorted(bins),key=bins.get)
        mass=bins[peak]
        while mass<volume*.7 and (hi<max(bins) or lo>min(bins)):
            if bins.get(hi+1,-1)>=bins.get(lo-1,-1):
                hi+=1
                mass+=bins[hi]
            else:
                lo-=1
                mass+=bins[lo]
        st=dict(ny=pv/volume if volume else None,poc=peak+.5,val=lo,vah=hi+1,
                shape=(profile(history,None) or {}).get('shape','—'))
        if day=='2026-08-12' and i<len(aug['s']):
            orig=aug['s'][i]
            for key in ('ny','poc','val','vah'):
                if orig.get(key) is not None:
                    st[key]=orig[key]
        s['states'].append(st)

page=Path(__file__).with_name('profile.html').read_text()
Path(sys.argv[2]).write_text(page.replace('/*DATA*/{}',json.dumps(data,separators=(',',':'),allow_nan=False).replace('<',r'\u003c')))
