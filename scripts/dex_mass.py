"""Plan/collect a bounded batch of up to 100. Never publish or mutate registry."""
import argparse,json,sys
from pathlib import Path
from collections import Counter

def plan(start,end):
    if not 1<=start<=end<=2000 or end-start+1>100:raise ValueError('Intervalo válido: até 100 espécies')
    return [{'start':i,'end':min(i+19,end),'id':f'{i:04}-{min(i+19,end):04}'} for i in range(start,end+1,20)]
def collect(root,start,end):
    rows={}
    duplicates=[]
    for p in sorted(root.rglob('batch-report.json')):
        for item in json.loads(p.read_text())['items']:
            n=item['number']
            if n in rows:duplicates.append(n)
            rows[n]=item
    wanted=list(range(start,end+1))
    items=[rows.get(n,{'number':n,'state':'missing','editorial_ready':False}) for n in wanted]
    stats=Counter(x['state'] for x in items)
    return {'range':[start,end],'requested':len(wanted),'states':dict(stats),'ready':sum(x.get('editorial_ready') is True for x in items),'duplicates':duplicates,'items':items,'all_ready':not duplicates and all(x.get('editorial_ready') is True for x in items)}
def main():
    p=argparse.ArgumentParser();p.add_argument('action',choices=['plan','collect']);p.add_argument('--start',type=int,required=True);p.add_argument('--end',type=int,required=True);p.add_argument('--root',type=Path,default=Path('dex-mass'));a=p.parse_args();shards=plan(a.start,a.end)
    if a.action=='plan':print(json.dumps({'include':shards},separators=(',',':')));return
    a.root.mkdir(parents=True,exist_ok=True);data=collect(a.root,a.start,a.end)
    (a.root/'mass-report.json').write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps({k:v for k,v in data.items() if k!='items'},ensure_ascii=False))
if __name__=='__main__':main()
