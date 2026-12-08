#!/usr/bin/env python3
"""Resume an existing dex-mass artifact; fill sourced fields without rebuilding learnsets.
Machine translations and uncertain media are explicitly pending editorial review.
"""
import argparse, collections, copy, hashlib, json, os, re, shutil, sys
from pathlib import Path
from urllib.parse import quote,urljoin
import dex_batch as b
import dex_editorial as e
import dex_media_catalog as mc

# Existing approved design uses the corresponding generation's shared sprite pack.
# These are labelled fallbacks, not claims that releases have identical sprites.
PACKS={'black-2-white-2':'black-white','sun-moon':'ultra-sun-ultra-moon','blue-japan':'red-blue'}
PACK_SOURCE='https://github.com/PokeAPI/sprites/blob/master/README.md'
JP_TEXT_SOURCE='https://bulbapedia.bulbagarden.net/wiki/Pok%C3%A9dex_entry_recycling'
MODEL_VERSIONS={('en','pb'):'1.9',('ja','en'):'1.1',('es','en'):'1.9'}
GEN={v:k for k,v in b.ROMAN.items()}
def load(p):return json.loads(p.read_text(encoding='utf-8'))
def sha(x):return hashlib.sha256(x.encode()).hexdigest()
def source_url(sp):return b.API+'pokemon-species/'+str(sp['id'])+'/'
def entry_src(entries,key):
    """Use actual version text. Never copy a different game's untranslated description."""
    if key in ('red-jp','green-jp'):
        x=entries.get('red',{})
        ja=x.get('ja-hrkt') or x.get('ja')
        if not ja:return None
        # Identical Japanese text in a later release may have an exact English counterpart.
        for ver,y in entries.items():
            if ver not in ('red','blue') and (y.get('ja-hrkt')==ja or y.get('ja')==ja) and y.get('en'):
                return (y['en'],'en',ver,'same_japanese_text')
        return (ja,'ja','red','japanese_red_green')
    if key in ('rb','blue-jp'):
        # English R/B entries derive from Japanese Blue; never use JP Red text for this.
        x=entries.get('blue',{})
        if x.get('en'):return (x['en'],'en','blue','english_rb_japanese_blue')
        return None
    ver=next(iter(b.VERSION_NAMES.get(key,{key})))
    x=entries.get(ver,{})
    for lang in ('pt-br','pt-BR','pt','en','ja','ja-hrkt'):
        if x.get(lang):return (x[lang],('ja' if lang=='ja-hrkt' else lang),ver,'exact_version')
    return None

class Translator:
    def __init__(self,cache,enabled=False):
        self.cache=Path(cache);self.cache.mkdir(parents=True,exist_ok=True);self.engine=None;self.error=None;self.enabled=enabled
        if enabled:
            try: self.setup()
            except Exception as exc:self.error=str(exc)
    def setup(self):
        import argostranslate.package as pkg
        import argostranslate.translate as tr
        installed={(x.from_code,x.to_code,x.package_version) for x in pkg.get_installed_packages()}
        wanted=[(a,b,v) for (a,b),v in MODEL_VERSIONS.items() if (a,b,v) not in installed]
        if wanted:
            pkg.update_package_index();available=pkg.get_available_packages()
            for a,b,v in wanted:
                p=next(x for x in available if (x.from_code,x.to_code,x.package_version)==(a,b,v))
                pkg.install_from_path(p.download())
        self.engine=tr
    def translate(self,text,lang):
        if lang in ('pt-BR','pt-br','pt','pb'):return text,'source_portuguese'
        if lang not in ('en','ja','es'):return None,None
        k=sha(json.dumps([text,lang,sorted((str(k),v) for k,v in MODEL_VERSIONS.items())],ensure_ascii=False))
        p=self.cache/(k+'.json')
        if p.exists():return load(p)['translation'],'machine_ptbr_cached'
        if not self.engine:return None,None
        try:
            # Explicit route prevents an accidental pivot or unrelated language.
            x=self.engine.translate(text,lang,'en') if lang!='en' else text
            out=self.engine.translate(x,'en','pb').strip()
            if not out or out==text or len(out)<8:return None,None
            b.write_json(p,{'translation':out,'language':lang,'source_sha256':sha(text),'models':str(MODEL_VERSIONS)})
            return out,'machine_ptbr'
        except Exception as exc:
            self.error=str(exc);return None,None

def variants_for(d,r,variants):
    return next((v for v in variants if v['name']==r.get('api_slug')),None) or next((v for v in variants if v.get('is_default')),None)
def form_variant(d,f,variants):
    return next((v for v in variants if f.get('api_slug')==v['name'] or f.get('name')==b.form_name(d['species'],v['name'])),None)
def fill_sprites(d,key,r,variants,changes):
    group=b.EDITION.get(key);gen=GEN.get(r.get('gen'))
    if not group or gen is None:return
    units=[(r,variants_for(d,r,variants),f'records.{key}')]+[(f,form_variant(d,f,variants),f'records.{key}.forms.{i}') for i,f in enumerate(r.get('forms',[]))]
    for unit,v,path in units:
        if not v:continue
        # Only exact form; never assign another species' or form's image.
        if path!=f'records.{key}' and not unit.get('stat_names') and unit.get('stats'):
            st,names,_=b.stats_for(v,gen)
            if unit['stats']==st:
                unit['stat_names']=names;changes.append({'path':path+'.stat_names','kind':'form_stat_labels','source':b.API+'pokemon/'+str(v['id'])+'/'})
        actual=PACKS.get(group,group);sprites=b.sprite_for(v,actual,gen,key)
        for k in ('sprite','sprite_shiny','sprite_female','sprite_shiny_female'):
            if unit.get(k):continue
            val=sprites.get(k);kind='edition_sprite'
            if actual!=group:kind='shared_pack_fallback'
            if k=='sprite_shiny' and gen==1 and not val:
                val=v.get('sprites',{}).get('other',{}).get('home',{}).get('front_shiny');kind='modern_shiny_fallback_gen1'
            if not val:continue
            unit[k]=val
            changes.append({'path':path+'.'+k,'kind':kind,'source':val,'variant':v['name'],'pack':actual})
            if kind!='edition_sprite':
                unit.setdefault('sprite_provenance',{})[k]={'kind':kind,'source_pack':actual,'source':PACK_SOURCE,'note':'Representação alternativa, não sprite nativo desta edição.'}

def media_rows(doc,base):
    """Keep row context and each source namespace; do not treat references as certified appearances."""
    cats={'en el anime':'anime','en las películas':'films','en los cortos':'animations','en otras animaciones':'animations','en el manga':'manga'}
    rows=[];spins=[]
    for tab in doc.tables:
        h=tab['heading'].lower().split('editar')[0].strip(' [')
        if h in cats:
            for cells in tab['rows']:
                if len(cells)<2:continue
                label=' '.join(x['text'] for x in cells[:-1]);context=cells[-1]['text']
                codes=list(dict.fromkeys(re.findall(r'(?<![A-Z0-9])(?:EP|PMS|P|PK|GEN|EVO|LCP|TOON|MP|PV|M|AG|DP|BW|XY|SM|JN|HZ)\d{1,4}(?![A-Z0-9])',label)))
                if not codes or not context:continue
                rows.append({'category':cats[h],'namespace':'wikidex','codes':codes,'label':label,'context_es':context,'source':base,'status':'verify_context_title_and_numbering'})
        elif h in ('otros videojuegos','en otros videojuegos'):
            for cells in tab['rows']:
                if len(cells)<2:continue
                name=cells[-2]['text'];context=cells[-1]['text']
                if not name or not context or name.lower() in ('edición','juego','videojuego'):continue
                if re.search(r'no aparece|no está disponible|no se puede obtener',context,re.I):continue
                spins.append({'game_source_label':name,'context_es':context,'source':base,'status':'verify_game_identity_and_appearance'})
    return rows,spins

def apply(folder,output,translator,fetcher=None):
    f=next((folder/'pokemon').glob('*.json'))
    prior=load(folder/'report.json')
    if b.digest(f.read_bytes())!=prior['candidate_sha256']:raise ValueError('Hash de candidato divergente')
    d=load(f);original=copy.deepcopy(d);sp=load(folder/'evidence/species.json');variants=load(folder/'evidence/varieties.json');ev=load(folder/'editorial-evidence.json')
    entries=ev['sources']['pokedex_entries']['entries'];locations=ev['sources']['locations'].get('locations',{})
    changes=[];unresolved=[];translations=[]
    for key,r in d['records'].items():
        path='records.'+key
        if not r.get('pokedex_number'):
            national=next((v['entry_number'] for v in sp.get('pokedex_numbers',[]) if b.api_name(v['pokedex'])=='national'),None)
            if national is not None:
                r['pokedex_number']=f'Nacional #{national:04}';changes.append({'path':path+'.pokedex_number','kind':'national_number_only','source':source_url(sp),'note':'Número nacional confirmado; não afirma ausência de numeração regional.'})
        fill_sprites(d,key,r,variants,changes)
        src=entry_src(entries,key)
        if not r.get('pokedex_entry'):
            if src:
                value,lang,ver,how=src
                out,kind=translator.translate(value,lang)
                if out:
                    r['pokedex_entry']=out
                    item={'path':path+'.pokedex_entry','kind':kind,'source':source_url(sp),'source_version':ver,'source_lang':lang,'mapping':how,'source_hash':sha(value)}
                    if how!='exact_version':item['mapping_source']=JP_TEXT_SOURCE
                    changes.append(item);translations.append(item)
                else:unresolved.append({'path':path+'.pokedex_entry','reason':'translation_unavailable','source_version':ver,'source_lang':lang})
            else:unresolved.append({'path':path+'.pokedex_entry','reason':'no_exact_source_entry'})
        if locations.get(key) and e.location_pt(locations[key])[0]=='unavailable':
            unresolved.append({'path':path,'reason':'edition_availability_conflict','source':ev['sources']['locations']['url']})
        elif (not r.get('encounters') and re.search(r'obtenção em revisão|sem encontro documentado',r.get('obtaining') or '',re.I)) and locations.get(key):
            raw=locations[key]
            if not re.search(r'not yet available|not available|unobtainable',raw,re.I):
                out,kind=translator.translate(raw,'en')
                if out:
                    r['obtaining']=out;changes.append({'path':path+'.obtaining','kind':'machine_location','source':ev['sources']['locations']['url'],'source_hash':sha(raw)})
    # Gather actual appearance text for editorial completion, but do not insert invented title/year/code.
    if fetcher:
        es=next((n['name'] for n in sp.get('names',[]) if b.api_name(n['language'])=='es'),d['name'])
        url='https://www.wikidex.net/wiki/'+quote(es.replace(' ','_'))
        try:
            rows,spins=media_rows(e.parse_html(fetcher.bytes(url)),url)
            for x in rows+spins:
                # Translate context rather than invent a scene or game participation.
                out,kind=translator.translate(x['context_es'],'es')
                if out:x['context_ptbr']=out;x['translation_status']=kind
            films=d['media_appearances']['films'];known={f.get('code') for f in films}
            for x in rows:
                if x['category']!='films' or len(x['codes'])!=1 or not x.get('context_ptbr'):continue
                match=re.fullmatch(r'P(\d{1,2})',x['codes'][0])
                if not match or int(match[1]) not in mc.FILMS:continue
                n=int(match[1]);code=f'M{n:02}'
                if code in known or re.search(r'no aparece|mención|mencionado',x['context_es'],re.I):continue
                year,en,pt,ja=mc.FILMS[n]
                films.append({'code':code,'title_en':en,'title_pt':pt,'title_ja':ja,'title':pt,'year':year,'category':'Filme','description':x['context_ptbr'],'source':url,'metadata_sources':[mc.FILM_SOURCE,mc.BR_SOURCE],'review_status':'machine_context_pending'})
                known.add(code);changes.append({'path':'media_appearances.films.'+code,'kind':'film_context','source':url})
            spin=d['spin_off_games']['entries'];known={f.get('game') for f in spin}
            for x in spins:
                meta=mc.SPIN.get(x['game_source_label'].lower())
                if not meta or not x.get('context_ptbr'):continue
                name,year,category,ref=meta
                if name in known:continue
                spin.append({'game':name,'year':year,'category':category,'description':x['context_ptbr'],'source':url,'metadata_source':ref,'review_status':'machine_context_pending'})
                known.add(name);changes.append({'path':'spin_off_games.entries.'+name,'kind':'spinoff_context','source':url})
            b.write_json(output/'media-context.json',{'source':url,'appearance_rows':rows,'spin_off_rows':spins,'status':'verify_metadata_and_context'})
        except Exception as exc:
            b.write_json(output/'media-context.json',{'source':url,'error':str(exc)})
    # Preserve all curated records/move arrays, identity and existing media.
    assert original['species']==d['species'] and original['number']==d['number']
    assert all(d['media_appearances'][k][:len(original['media_appearances'][k])]==original['media_appearances'][k] for k in ('anime','films','animations','manga'))
    assert d['spin_off_games']['entries'][:len(original['spin_off_games']['entries'])]==original['spin_off_games']['entries']
    assert all(r['moves_by_method']==d['records'][key]['moves_by_method'] for key,r in original['records'].items())
    d['audit']['status']='partial'
    d['audit']['pending_verification']=list(dict.fromkeys(d['audit'].get('pending_verification',[])+['Revisar traduções automáticas e equivalências de sprites; reconciliar metadados de mídias e derivados.']))
    target=output/'pokemon'/f.name;b.write_json(target,d)
    q=b.quality_report(target,output,d['species'])
    b.write_json(output/'fill-report.json',{'species':d['species'],'input_sha256':prior['candidate_sha256'],'output_sha256':b.digest(target.read_bytes()),'changes':changes,'unresolved':unresolved,'quality':q,'translation_error':translator.error})
    b.write_json(output/'publication-status.json',{'ready':False,'blockers':['editorial_review_required','hash_changed'],'optional_illustrations':q['warnings']})
    e.blogger(d,output,(b.ROOT/'templates/blogger-card.html').read_text(),b.write_json,False)
    # Previously generated report is retained as provenance, never misrepresented as current certificate.
    counts=collections.Counter(x['kind'] for x in changes)
    return {'number':int(d['number']),'species':d['species'],'state':'enriched_pending','quality':q,'changes':dict(counts),'unresolved':len(unresolved),'ready':False,'translation_error':translator.error}

def main():
    p=argparse.ArgumentParser();p.add_argument('--input',type=Path,required=True);p.add_argument('--output',type=Path,required=True);p.add_argument('--start',type=int,default=18);p.add_argument('--end',type=int,default=117);p.add_argument('--cache',type=Path,default=Path('.dex-fill-cache'));p.add_argument('--translate',action='store_true');p.add_argument('--wiki',action='store_true');a=p.parse_args()
    if not 1<=a.start<=a.end<=2000 or a.end-a.start>=100:p.error('Intervalo máximo 100')
    if a.input.resolve()==a.output.resolve() or a.input.resolve() in a.output.resolve().parents:p.error('Saída separada da entrada')
    t=Translator(a.cache/'translations',a.translate);s=b.Sources(a.cache/'sources') if a.wiki else None
    folders={int(f.name.split('-')[0]):f for f in a.input.glob('*/species/*') if f.is_dir() and (f/'report.json').exists()}
    rows=[]
    for n in range(a.start,a.end+1):
        try:
            folder=folders[n];out=a.output/'species'/folder.name
            shutil.copytree(folder,out,dirs_exist_ok=True)
            row=apply(folder,out,t,s);print(n,row['species'],row['changes'],row['quality'],flush=True)
        except Exception as exc:row={'number':n,'state':'error','error':str(exc),'ready':False};print(row,flush=True)
        rows.append(row);b.write_json(a.output/'fill-batch-report.json',{'items':rows,'translator_error':t.error})
    return 1 if any(x['state']=='error' for x in rows) else 0
if __name__=='__main__':sys.exit(main())
