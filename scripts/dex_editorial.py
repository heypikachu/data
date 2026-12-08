"""Evidence-first enrichment. No source is interpreted as exhaustive without review."""
import re
from collections import defaultdict
from html.parser import HTMLParser
from urllib.parse import unquote, urljoin, quote
from html import escape
import json
from pathlib import Path

def clean(s): return ' '.join(s.split())
def norm(s): return re.sub(r'[^a-z0-9]','',s.lower())
# Source labels are deliberately exact; never infer a version from similar wording.
GAME_LABELS={
'red':'rb','blue':'rb','yellow':'yellow','gold':'gold','silver':'silver','crystal':'crystal',
'ruby':'ruby','sapphire':'sapphire','emerald':'emerald','firered':'firered','leafgreen':'leafgreen',
'diamond':'diamond','pearl':'pearl','platinum':'platinum','heartgold':'heartgold','soulsilver':'soulsilver',
'black':'black','white':'white','black2':'black2','white2':'white2','x':'x','y':'y','omegaruby':'omega-ruby',
'alphasapphire':'alpha-sapphire','sun':'sun','moon':'moon','ultrasun':'ultra-sun','ultramoon':'ultra-moon',
'letsgopikachu':'lets-go-pikachu','letsgoeevee':'lets-go-eevee','sword':'sword','shield':'shield',
'brilliantdiamond':'brilliant-diamond','shiningpearl':'shining-pearl','legendsarceus':'legends-arceus',
'scarlet':'scarlet','violet':'violet','legendsza':'za'}
UNAVAILABLE={'notavailableinthisgame','notavailable','unobtainable'}
class Tables(HTMLParser):
    """Retain heading context, rows, links and visible text without a third-party DOM."""
    def __init__(self):
        super().__init__(convert_charrefs=True);self.heading='';self.h=None;self.htext=[];self.sections=[];self.tables=[];self.depth=0;self.table=None;self.row=None;self.cell=None;self.link=None;self.section=[]
    def handle_starttag(self,t,attrs):
        a=dict(attrs)
        if re.fullmatch('h[1-6]',t):
            self.h=t;self.htext=[]
        if t=='table':
            if self.depth==0:self.table={'heading':self.heading,'rows':[]}
            self.depth+=1
        if self.depth==1 and t=='tr':self.row=[]
        if self.depth==1 and t in ('td','th') and self.row is not None:self.cell={'text':[],'links':[],'labels':[],'tag':t}
        if t in ('br','li') and self.cell is not None:self.cell['text'].append('\n')
        if self.cell is not None and t=='span' and 'igame' in a.get('class',''):self.cell['labels'].append(len(self.cell['text']))
        if t=='a' and a.get('href'):self.link={'href':a['href'],'text':[]}
    def handle_data(self,s):
        if self.h:self.htext.append(s)
        if self.cell is not None:self.cell['text'].append(s)
        if self.link is not None:self.link['text'].append(s)
    def handle_endtag(self,t):
        if t==self.h:
            self.heading=clean(''.join(self.htext));self.sections.append({'level':int(t[1]),'heading':self.heading,'links':[]});self.h=None
        if t=='a' and self.link is not None:
            v={**self.link,'text':clean(''.join(self.link['text']))}
            if self.cell is not None:self.cell['links'].append(v)
            if self.sections:self.sections[-1]['links'].append(v)
            self.link=None
        if self.depth==1 and t in ('td','th') and self.cell is not None:
            c=self.cell;c['text']=clean(' '.join(c['text']));self.row.append(c);self.cell=None
        if self.depth==1 and t=='tr' and self.row is not None:self.table['rows'].append(self.row);self.row=None
        if t=='table' and self.depth:
            self.depth-=1
            if self.depth==0:self.tables.append(self.table);self.table=None

def parse_html(raw):
    p=Tables();p.feed(raw.decode('utf-8',errors='replace') if isinstance(raw,bytes) else raw);return p

def location_rows(doc):
    out={}
    for tab in doc.tables:
        if not re.search(r'where to find|game locations',tab['heading'],re.I):continue
        for row in tab['rows']:
            if len(row)<2:continue
            label=row[0]
            # PokémonDB attaches individual game labels in separate spans.
            labels=[a['text'] for a in label['links']]
            # Labels without links frequently appear as spans; parse known game names longest-first.
            raw=label['text']; found=[]
            while raw.strip():
                raw=raw.strip()
                hit=None
                for name in sorted(GAME_LABELS,key=len,reverse=True):
                    for i in range(1,len(raw)+1):
                        if norm(raw[:i])==name and (i==len(raw) or not raw[i].isalnum()):
                            hit=(name,i);break
                    if hit:break
                if not hit:break
                found.append(hit[0]);raw=raw[hit[1]:]
            for label_text in labels:
                key=norm(label_text)
                if key in GAME_LABELS:found.append(key)
            value=' '.join(c['text'] for c in row[1:]).strip()
            for game in found:
                key=GAME_LABELS[game]
                if key in out and out[key]!=value:out[key]='; '.join(dict.fromkeys([out[key],value]))
                else:out[key]=value
    return out

def location_pt(value):
    """Translate only unambiguous method labels; complex routes stay evidence for review."""
    v=clean(value)
    if re.fullmatch(r'Not available in this game|Not available|Unobtainable',v,re.I):return ('unavailable',None)
    if re.fullmatch(r'Trade/migrate from another game|Trade from another game|Trade',v,re.I):return ('available','Obtenção por troca ou transferência de outro jogo compatível, conforme a edição.')
    m=re.fullmatch(r'Evolve ([A-Za-z0-9 .\-/]+)',v,re.I)
    if m:return ('available','Evolua '+clean(m.group(1).replace('/',' ou '))+'.')
    if re.fullmatch(r'Route \d+(?:\s*,\s*\d+)*',v,re.I):return ('available',re.sub(r'Route','Rota',v,flags=re.I)+'.')
    return ('unresolved',None)

def identifiers(doc,base):
    """Index explicit linked identifiers; do not make a species appearance out of every link."""
    out=defaultdict(dict);kat=None;level=0
    for s in doc.sections:
        h=s['heading'].lower()
        if re.fullmatch(r'in (?:the )?(?:animation|anime)',h):kat='animation';level=s['level']
        elif h=='in the manga':kat='manga';level=s['level']
        elif h in ('in side games','side game data','in the spin-off games'):kat='spin_off';level=s['level']
        elif kat and s['level']<=level:kat=None
        if not kat:continue
        for a in s['links']:
            href=unquote(a['href']).split('#')[0];code=href.rsplit('/',1)[-1]
            if not href.startswith('/wiki/') or not a['text']:continue
            if kat=='animation' and re.fullmatch(r'(?:EP|AG|DP|BW|XY|SM|JN|HZ)\d{3}|M\d{2}',code):
                group='films' if re.fullmatch(r'M\d{2}',code) else 'anime'
            elif kat=='manga' and re.fullmatch(r'(?:PS|PASM|PAP|JBA|ETP|PM|JNM)\d+',code):group='manga'
            elif kat=='spin_off' and ('Pokémon' in a['text'] or 'Pokemon' in a['text']):group='spin_off'
            elif kat=='animation' and re.search(r'Origins|Generations|Evolutions|GOTCHA|Animated Trailer|Twilight Wings',a['text'],re.I):group='animations'
            else:continue
            out[group][code]={'code':code,'label':a['text'],'source':urljoin(base,a['href']),'section':s['heading'],'status':'candidate_requires_context'}
    return {k:list(v.values()) for k,v in out.items()}

def wikidex_media(doc,base):
    """WikiDex episode/chapter IDs use its own numbering; preserve the namespace."""
    found=defaultdict(dict)
    categories={'en el anime':'anime','en las películas':'films','en los cortos':'animations','en otras animaciones':'animations','en el manga':'manga'}
    for tab in doc.tables:
        heading=tab['heading'].lower().split('editar')[0].strip(' [')
        cat=categories.get(heading)
        if not cat:continue
        for row in tab['rows']:
            for cell in row[:2]:
                codes=re.findall(r'(?<![A-Z0-9])(?:EP|PMS|P|PK|GEN|EVO|LCP|TOON|MP|PV|M|AG|DP|BW|XY|SM|JN|HZ)\d{1,4}(?![A-Z0-9])',cell['text'])
                for code in codes:
                    link=next((x for x in cell['links'] if code in x['text'] or code in x['href']),None)
                    found[cat][code]={'code':code,'label':code,'source':urljoin(base,link['href']) if link else base,'section':tab['heading'],'namespace':'wikidex','status':'candidate_requires_context_and_numbering'}
    return {k:list(v.values()) for k,v in found.items()}

def evidence(d,sp,source,folder,write_json):
    slug=d['species'];name=d['name'];findings=[];sources={}
    db='https://pokemondb.net/pokedex/'+slug
    wiki='https://bulbapedia.bulbagarden.net/wiki/'+quote(name)+'_(Pok%C3%A9mon)'
    for kind,url in [('locations',db),('media',wiki)]:
        try:
            doc=parse_html(source.bytes(url))
            if kind=='locations':
                rows=location_rows(doc)
                if not rows:raise ValueError('Tabela de localização não reconhecida')
                sources[kind]={'url':url,'locations':rows}
            else:
                ids=identifiers(doc,url)
                if not ids:raise ValueError('Nenhum identificador reconhecido nas seções')
                sources[kind]={'url':url,'candidates':ids}
        except Exception as e:sources[kind]={'url':url,'error':str(e)}
    if 'error' in sources['media']:
        es=next((v['name'] for v in sp.get('names',[]) if v.get('language',{}).get('name')=='es'),name)
        altwiki='https://www.wikidex.net/wiki/'+quote(es.replace(' ','_'))
        try:
            candidates=wikidex_media(parse_html(source.bytes(altwiki)),altwiki)
            sources['media']['wikidex']={'url':altwiki,'candidates':candidates,'scope':'verify WikiDex numbering and context before merging'}
            if candidates:sources['media']['candidates']=candidates
        except Exception as e:sources['media']['wikidex']={'url':altwiki,'error':str(e)}
        alt=f'https://www.serebii.net/anime/dex/{sp["id"]:03}.shtml'
        try:
            doc=parse_html(source.bytes(alt))
            candidates={}
            for tab in doc.tables:
                for row in tab['rows']:
                    for cell in row:
                        for link in cell['links']:
                            if re.search(r'/anime/epiguide/[^?#]+/\d+\.shtml',link['href']):
                                url=urljoin(alt,link['href'])
                                candidates[url]={'label':link['text'],'source':url,'status':'candidate_requires_context'}
            sources['media']['fallback']={'url':alt,'anime_candidates':list(candidates.values()),'scope':'anime only; manga, films and spin-offs remain pending'}
        except Exception as e:sources['media']['fallback']={'url':alt,'error':str(e)}
    loc=sources['locations'].get('locations',{})
    for edition,r in d['records'].items():
        value=loc.get(edition)
        if value:
            status,pt=location_pt(value)
            if status=='available' and pt:
                # Override only generic/unverified text, retaining any detailed encounter rows.
                old=r.get('obtaining') or ''
                if pt.startswith('Evolua ') and r.get('evolves_from') and re.search(r'\bnível \d+\b',r['evolves_from'],re.I):
                    pt='Evolução de '+r['evolves_from'].rstrip('.')+'.'
                if not r.get('encounters') and (not old or re.search(r'sem encontro documentado|obtenção em revisão|conferir troca',old,re.I)):
                    r['obtaining']=pt;findings.append({'path':f'records.{edition}.obtaining','before':old,'after':pt,'source':db,'kind':'specific_method'})
            elif status=='unavailable':findings.append({'path':f'records.{edition}','kind':'availability_conflict','source':db,'evidence':value})
            else:findings.append({'path':f'records.{edition}.obtaining','kind':'needs_review','source':db,'evidence':value})
        else:findings.append({'path':f'records.{edition}.obtaining','kind':'source_not_mapped','source':db})
    # Exact PokeAPI entry per game, language and source. No invented Brazilian translation.
    entries=defaultdict(dict)
    for x in sp.get('flavor_text_entries',[]):
        ver=x.get('version',{}).get('name');lang=x.get('language',{}).get('name')
        if ver and lang in ('en','ja','ja-hrkt','pt','pt-br','pt-BR'):entries[ver][lang]=clean(x['flavor_text'])
    sources['pokedex_entries']={'url':f"https://pokeapi.co/api/v2/pokemon-species/{sp['id']}/",'entries':dict(entries)}
    existing={}
    for category,items in d.get('media_appearances',{}).items():
        if isinstance(items,list):existing[category]={x.get('episode_code') or x.get('code') for x in items if isinstance(x,dict)}
    missing={}
    for k,items in sources['media'].get('candidates',{}).items():
        if k!='spin_off':missing[k]=[x for x in items if x['code'] not in existing.get(k,set())]
    write_json(folder/'editorial-evidence.json',{'species':slug,'sources':sources,'changes_and_conflicts':findings,'unmatched_media_candidates':missing,'review_required':True})
    return {'sources_ok':sum('error' not in x for x in sources.values()),'locations_mapped':len(loc),'location_changes':sum(x['kind']=='specific_method' for x in findings),'media_candidates':sum(len(v) for v in sources['media'].get('candidates',{}).values()),'media_unmatched':sum(len(v) for v in missing.values()),'source_errors':{k:v['error'] for k,v in sources.items() if 'error'in v}}

# Approval is tied to exact candidate content; optional illustration warnings never block.
CHECKLIST=('identity','editions_forms','learnsets_history','special_methods','locations','entries_ptbr','sprites_footprint','media_spinoff_text','visual')
def approval(d,quality,report,receipt):
    blockers=[]
    if quality['blocking']:blockers.append('quality_gate')
    if report.get('source_match_count')!=report.get('source_row_count') or not report.get('source_row_count'):blockers.append('direct_moves')
    if report.get('independent_triage_flags'):blockers.append('independent_move_triage')
    if report.get('technical_flags'):blockers.append('technical_discrepancies')
    if report.get('pending'):blockers.append('editorial_pending')
    if report.get('editorial',{}).get('source_errors'):blockers.append('source_errors')
    if not isinstance(receipt,dict) or receipt.get('sha256')!=report['candidate_sha256']:blockers.append('missing_hash_bound_review')
    else:
        for key in CHECKLIST:
            item=receipt.get('checks',{}).get(key)
            if not isinstance(item,dict) or item.get('status')!='verified' or not item.get('evidence'):blockers.append('review:'+key)
    return {'ready':not blockers,'blockers':blockers,'optional_illustrations':quality['warnings']}

def blogger(d,folder,template,write_json,ready=False):
    name=d['name'];slug=d['species'];num=d['number'];title=f'{name} #{num} | Pokédex Nacional do Hey!Pikachu'
    records=d.get('records',{})
    valid=[r for r in records.values() if len(r.get('stats') or [])==6 and r.get('pokedex_entry') and not re.search(r'pendente|revisão',str(r['pokedex_entry']),re.I)]
    r=valid[-1] if valid else next(iter(records.values()),{})
    types=', '.join(d.get('types',[]));forms=sorted({f.get('name') for x in records.values() for f in x.get('forms',[]) if f.get('name') and f.get('name')!=name})
    vals={'NAME':name,'SLUG':slug,'NUMBER':num,'TITLE':title,'COVER_URL':'INSIRA_URL_REAL_DA_CAPA_BLOGGER',
          'ALT':f'{name} #{num} na Pokédex dexH!P, Pokémon dos tipos {types}, com evoluções, atributos, golpes e localizações.',
          'LEAD':f'{name} é o Pokémon #{num} da Pokédex Nacional, conhecido como {d.get("species_name") or "classificação em revisão"} e pertencente aos tipos {types}.',
          'EVOLUTION':f'Evolução anterior: {r.get("evolves_from") or "sem evolução anterior"}. '+('Outras formas conhecidas: '+', '.join(forms)+'. A disponibilidade depende da edição selecionada.' if forms else ''),
          'ENTRY':r.get('pokedex_entry') or 'Entrada da Pokédex ainda em revisão — não publicar.',
          'ENTRY_SOURCE':f'Descrição da Pokédex em {r.get("game_name","edição em revisão")}',
          'JAPANESE':f'{d.get("japanese",{}).get("kanji") or "—"} ({d.get("japanese",{}).get("romaji") or "—"})',
          'HEIGHT':d.get('height') or '—','WEIGHT':d.get('weight') or '—','EGGS':', '.join(d.get('egg_groups',[]))}
    vals={k:escape(str(v),quote=True) for k,v in vals.items()}
    vals['STATS']=''.join(f'<div><span>{escape(str(k))}</span><strong>{escape(str(v))}</strong></div>' for k,v in zip(r.get('stat_names',[]),r.get('stats',[])))
    out=re.sub(r'\{\{([A-Z_]+)\}\}',lambda m:vals[m.group(1)],template)
    if not ready:out='<!-- RASCUNHO NÃO LIBERADO: ver publication-status.json -->\n'+out
    dest=folder/('blogger.html' if ready else 'blogger.DRAFT.html');dest.write_text(out,encoding='utf-8')
    stale=folder/('blogger.DRAFT.html' if ready else 'blogger.html');stale.unlink(missing_ok=True)
    desc=f'{name} na Pokédex: tipos, atributos, evoluções, fraquezas, golpes e localizações por jogo. Guia completo em português na dexH!P.'
    if len(desc)>150:desc=f'{name} na dexH!P: atributos, tipos, golpes, evoluções e localizações por jogo. Guia em português.'
    write_json(folder/'seo.json',{'status':'ready_for_cover' if ready else 'draft_only','title':title,'slug':f'pokemon-{slug}-pokedex','description':desc,'tags':['Pokédex','dexH!P',name],'cover_filename':f'{slug}-pokedex-completa-dexhp-heypikachu.webp'})
