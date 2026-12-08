#!/usr/bin/env python3
"""Final artifact pass for proven game-specific absences and regional dex identifiers."""
import argparse,collections,json,re,sys
from pathlib import Path
import dex_batch as b
import dex_editorial as e
import dex_verify as verify
ALOLA_SOURCE='https://bulbapedia.bulbagarden.net/wiki/National_Pok%C3%A9dex'
def fix(d,sp,entries):
    changes=[]
    numbers={b.api_name(x['pokedex']):x['entry_number'] for x in sp.get('pokedex_numbers',[])}
    for key,r in d['records'].items():
        if key in ('sun','moon','ultra-sun','ultra-moon'):
            regional='updated-alola' if key.startswith('ultra-') else 'original-alola'
            if regional not in numbers and not entries.get(key):
                val='Não possui entrada própria na Pokédex desta edição, pois a espécie não integra a Pokédex de Alola.'
                number=f"Sem número regional · Nacional #{numbers['national']:04}"
                for k,v in [('pokedex_entry',val),('pokedex_number',number)]:
                    if r.get(k)!=v and not (k=='pokedex_entry' and r.get(k) and re.search(r'não possui|não há|sem entrada',r[k],re.I)):
                        changes.append({'path':f'records.{key}.{k}','before':r.get(k),'after':v,'source':ALOLA_SOURCE,'kind':'documented_no_regional_dex_entry'})
                        r[k]=v
        elif key=='za':
            parts=[f'{label} #{numbers[n]:03}' for n,label in [('lumiose-city','Lumiose'),('hyperspace','Hyperspace Lumiose')] if n in numbers]
            if parts:
                v=' / '.join(parts)
                if r.get('pokedex_number')!=v and (not r.get('pokedex_number') or re.match(r'Nacional|National',r['pokedex_number'],re.I) or 'hyperspace' in numbers and 'hyperspace' not in r['pokedex_number'].lower()):
                    changes.append({'path':f'records.{key}.pokedex_number','before':r.get('pokedex_number'),'after':v,'source':b.API+'pokemon-species/'+str(sp['id'])+'/','kind':'za_regional_number'})
                    r['pokedex_number']=v
    return changes
def main():
    p=argparse.ArgumentParser();p.add_argument('--input',type=Path,required=True);p.add_argument('--expected',type=int,default=100);a=p.parse_args()
    rows=[];counts=collections.Counter();seen=set()
    for f in sorted(a.input.rglob('evidence/varieties.json')):
        root=f.parent.parent
        target=next((root/'pokemon').glob('*.json'));d=json.loads(target.read_text())
        sp=json.loads((root/'evidence/species.json').read_text());variants=json.loads(f.read_text());entries=json.loads((root/'editorial-evidence.json').read_text())['sources']['pokedex_entries']['entries']
        number=int(d['number'])
        if number in seen:raise ValueError(f'Duplicated candidate: {number}')
        seen.add(number)
        changes=fix(d,sp,entries)
        counts.update(x['kind'] for x in changes)
        if changes:
            d['audit']['sources']=list(dict.fromkeys(d['audit'].get('sources',[])+[x['source'] for x in changes]))
            b.write_json(target,d)
        result=verify.validate_learnsets(d,variants)
        b.write_json(root/'moves-validation.json',result)
        q=b.quality_report(target,root,d['species'])
        b.write_json(root/'finalization-report.json',{'changes':changes,'quality':q,'moves':result['counts'],'sha256':b.digest(target.read_bytes()),'ready':False})
        b.write_json(root/'publication-status.json',{'ready':False,'blockers':['editorial_review_required','hash_changed'],'optional_illustrations':q['warnings']})
        e.blogger(d,root,(b.ROOT/'templates/blogger-card.html').read_text(),b.write_json,False)
        rows.append({'number':int(d['number']),'species':d['species'],'changes':len(changes),'quality':q,'moves':result['counts'],'ready':False})
        print(d['number'],d['species'],len(changes),q,flush=True)
    b.write_json(a.input/'finalization-summary.json',{'species':len(rows),'changes':dict(counts),'items':rows,'ready':0})
    if len(rows)!=a.expected:raise SystemExit(f'Expected {a.expected} candidates, found {len(rows)}')
if __name__=='__main__':main()
