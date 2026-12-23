import json,sys,glob
run=sys.argv[1]
m=json.load(open(f'runs/{run}/xmap.json'))
rows=[]
for f in sorted(glob.glob(f'runs/{run}/judge_*.json')):
    rows+=json.load(open(f))
S={'bot':{},'opus':{}}; wins={'bot':0,'opus':0,'tie':0}
for r in rows:
    q=r['qid']; x=m[q]; y='bot' if x=='opus' else 'opus'
    for lab,who in (('X',x),('Y',y)):
        for k,v in r[lab].items():
            if k!='errors': S[who].setdefault(k,[]).append(v)
        S[who].setdefault('nerr',[]).append(len(r[lab].get('errors',[])))
    w=r['winner']; wins[{'X':x,'Y':y}.get(w,'tie')]+=1
    print(q, 'bot',r['X' if x=='bot' else 'Y']['total'],'opus',r['X' if x=='opus' else 'Y']['total'],'win',{'X':x,'Y':y}.get(w,'tie'))
for who in S:
    print(who, {k:round(sum(v)/len(v),1) for k,v in S[who].items()}, 'sum_err',sum(S[who]['nerr']))
b=sum(S['bot']['total'])/len(S['bot']['total']); o=sum(S['opus']['total'])/len(S['opus']['total'])
print('wins',wins,'lost-points ratio (opus/bot)',round((100-o)/(100-b),2))

import re
ser={'bot':0,'opus':0}; mi={'bot':0,'opus':0}
for r in rows:
    x=m[r['qid']]; y='bot' if x=='opus' else 'opus'
    for lab,who in (('X',x),('Y',y)):
        for e in r[lab].get('errors',[]):
            # 23.12.2026: судьи иногда пишут в errors «Ошибок нет. Проверено: ...»; это не ошибка
            if re.match(r'\s*(ошибок нет|существенн\w* ошиб\w* нет|нет ошибок|непровер)',e,re.I): continue
            (mi if re.search(r'мелк|мелоч|не ошибка|шум',e,re.I) else ser)[who]+=1
print('errors serious',ser,'minor',mi)
