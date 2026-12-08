#!/usr/bin/env python3
"""Independent, artifact-based direct learnset validation. No changes to candidate contents."""
import argparse,collections,json,sys
from pathlib import Path
import dex_batch as b
def variants_for(d,r,variants):
    return next((v for v in variants if v["name"]==r.get("api_slug")),None) or next((v for v in variants if v.get("is_default")),None)
FORM_ALIASES={'Pikachu Ph. D.':'pikachu-phd','Cosplay Pikachu':'pikachu-cosplay','Partner Pikachu':'pikachu-starter'}
def form_variant(d,f,variants):
    return next((v for v in variants if f.get('api_slug')==v['name'] or FORM_ALIASES.get(f.get('name'))==v['name'] or f.get('name')==b.form_name(d['species'],v['name'])),None)
MOVE_ALIAS={'vicegrip':'visegrip'}
MOVE_ALIAS_SOURCE='https://bulbapedia.bulbagarden.net/wiki/Vise_Grip_(move)'
def validate_learnsets(d,variants):
    """Compare direct methods with actual source variant; alternate supervised audit only."""
    findings=[];counts=collections.Counter()
    def canon(rows):return {(a,MOVE_ALIAS.get(n,n),l) for a,n,l in rows}
    for key,r in d['records'].items():
        group=b.EDITION.get(key);units=[(r,variants_for(d,r,variants),'base')]
        for f in r.get('forms',[]):
            if f.get('moves_by_method'):units.append((f,form_variant(d,f,variants),f['name']))
        seen=set()
        for u,v,name in units:
            if not v or not group:
                findings.append({'edition':key,'form':name,'state':'unmapped'});counts['unmapped']+=1;continue
            local=b.auditor.local_rows(u['moves_by_method']);identity=(v['name'],frozenset(local))
            if identity in seen:continue
            seen.add(identity);source=b.auditor.source_rows(v,group);state='match'
            if not source and v['name']=='pikachu-gmax' and group=='sword-shield':
                base=next(x for x in variants if x.get('is_default'))
                inherited=b.auditor.source_rows(base,group)
                if inherited and canon(local)==canon(inherited):source=inherited;state='inherited_battle_form_match'
                else:state='source_empty'
            elif not source:state='source_empty'
            elif local==source:pass
            elif canon(local)==canon(source):state='historical_name_equivalent'
            else:state='difference'
            counts[state]+=1
            if state!='match':
                findings.append({'edition':key,'form':name,'variant':v['name'],'state':state,'missing':sorted(canon(source)-canon(local),key=str),'extra':sorted(canon(local)-canon(source),key=str),'source':MOVE_ALIAS_SOURCE if state=='historical_name_equivalent' else 'https://swordshield.pokemon.com/en-us/pokemon-galar-region/gigantamax-pikachu/' if state=='inherited_battle_form_match' else b.API+'pokemon/'+str(v['id'])+'/'})
    return {'counts':dict(counts),'findings':findings,'scope':'direct methods only; events and properties not certified'}

def main():
    p=argparse.ArgumentParser();p.add_argument('--input',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    folders=sorted(a.input.rglob('evidence/varieties.json'));counts=collections.Counter();species=[]
    for f in folders:
        root=f.parent.parent
        target=next((root/'pokemon').glob('*.json'))
        d=json.loads(target.read_text());variants=json.loads(f.read_text())
        result=validate_learnsets(d,variants);counts.update(result['counts'])
        species.append({'number':int(d['number']),'species':d['species'],'candidate_sha256':b.digest(target.read_bytes()),**result})
    report={'species':len(species),'counts':dict(counts),'scope':'direct methods only; events and properties not certified','items':species}
    b.write_json(a.output,report)
    print({k:v for k,v in report.items() if k!='items'})
    return 0 if all(k in ('match','historical_name_equivalent','inherited_battle_form_match') for k in counts) else 1
if __name__=='__main__':sys.exit(main())
