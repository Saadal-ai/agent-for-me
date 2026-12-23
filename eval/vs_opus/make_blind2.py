import json,random,os,sys
run,split,seed=sys.argv[1],sys.argv[2],int(sys.argv[3])
random.seed(seed)
qs=json.load(open('questions.json'))[split]
# 23.12.2026: имя прогона r1 оказалось занято прогоном 17.12, и новый замер затёр его xmap.json и blind/.
# Прогон привязан к одному набору: чужие ответы в bot/ или xmap.json другого набора означают ошибку в имени.
ids={q['id'] for q in qs}
xm=f'runs/{run}/xmap.json'
if os.path.exists(xm) and set(json.load(open(xm)))!=ids:
    sys.exit(f'runs/{run} уже занят другим набором (xmap.json); выберите новое имя прогона')
other=sorted({f.split('.')[0] for f in os.listdir(f'runs/{run}/bot')}-ids)
if other:
    sys.exit(f'runs/{run}/bot содержит ответы не из набора {split}: {other[:5]}; выберите новое имя прогона')
m={q['id']:random.choice(['bot','opus']) for q in qs}
json.dump(m,open(f'runs/{run}/xmap.json','w')); print(m)
os.makedirs(f'runs/{run}/blind',exist_ok=True)
for q in qs:
    i=q['id']
    b=f'runs/{run}/bot/{i}.tg.md'
    if not os.path.exists(b): b=f'runs/{run}/bot/{i}.uz.tg.md'
    src={'bot':b,'opus':f'runs/{run}/opus/{i}.md'}
    x=m[i]; y='bot' if x=='opus' else 'opus'
    for lab,s in (('X',x),('Y',y)):
        t=open(src[s]).read()
        lines=t.rstrip().splitlines()
        lines=[l if '/full' not in l else l.split('. ')[0].rstrip('.:')+'.' for l in lines]
        lines=[l for l in lines if l.strip() not in ('.',)]
        t='\n'.join(lines)
        open(f'runs/{run}/blind/{i}_{lab}.md','w').write(t.rstrip()+'\n')
