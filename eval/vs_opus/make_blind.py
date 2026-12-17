import json,sys,os
run=sys.argv[1]; split=sys.argv[2]
qs=json.load(open('questions.json'))[split]
m=json.load(open(f'runs/{run}/xmap.json'))
os.makedirs(f'runs/{run}/blind',exist_ok=True)
for q in qs:
    i=q['id']; x=m[i]; y='bot' if x=='opus' else 'opus'
    for lab,src in (('X',x),('Y',y)):
        open(f'runs/{run}/blind/{i}_{lab}.md','w').write(open(f'runs/{run}/{src}/{i}.md').read())
print('ok')
