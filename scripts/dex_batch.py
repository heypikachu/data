#!/usr/bin/env python3
"""dexH!P production engine: deterministic candidates, never editorial certification."""
import argparse, csv, hashlib, html, io, json, os, re, shutil, subprocess, sys, time
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError
from urllib.parse import quote
import audit_dex_production as auditor
import dex_editorial as editorial

ROOT = Path(__file__).resolve().parents[1]
API = 'https://pokeapi.co/api/v2/'
CSV = 'https://raw.githubusercontent.com/PokeAPI/pokeapi/master/data/v2/csv/'
OWN = 'https://raw.githubusercontent.com/heypikachu/data/main/'
ROMAN = dict(enumerate(('','I','II','III','IV','V','VI','VII','VIII','IX','X')))
TYPES = dict(zip(('normal','fighting','flying','poison','ground','rock','bug','ghost','steel','fire','water','grass','electric','psychic','ice','dragon','dark','fairy'),('Normal','Lutador','Voador','Venenoso','Terrestre','Pedra','Inseto','Fantasma','Aço','Fogo','Água','Grama','Elétrico','Psíquico','Gelo','Dragão','Sombrio','Fada')))
SHAPES = {'ball':'Corpo esférico','squiggle':'Corpo serpentino','fish':'Corpo de peixe','arms':'Cabeça e braços','blob':'Corpo amorfo','upright':'Corpo bípede','legs':'Cabeça e pernas','quadruped':'Corpo quadrúpede','wings':'Corpo alado','tentacles':'Tentáculos','heads':'Múltiplos corpos','humanoid':'Corpo humanoide','bug-wings':'Inseto alado','armor':'Corpo segmentado'}
HABITATS={'cave':'Cavernas','forest':'Florestas','grassland':'Campos','mountain':'Montanhas','rare':'Raro','rough-terrain':'Terrenos acidentados','sea':'Mar','urban':'Áreas urbanas','waters-edge':'Margens da água'}
COLORS={'black':'Preto','blue':'Azul','brown':'Marrom','gray':'Cinza','green':'Verde','pink':'Rosa','purple':'Roxo','red':'Vermelho','white':'Branco','yellow':'Amarelo'}
GROWTH={'slow':'Lento','medium':'Médio-rápido','fast':'Rápido','medium-slow':'Médio-lento','slow-then-very-fast':'Errático','fast-then-very-slow':'Flutuante'}
EGGS={'monster':'Monstro','water1':'Água 1','bug':'Inseto','flying':'Voador','ground':'Campo','fairy':'Fada','plant':'Grama','humanshape':'Humanoide','water3':'Água 3','mineral':'Mineral','indeterminate':'Amorfo','water2':'Água 2','ditto':'Ditto','dragon':'Dragão','no-eggs':'Não descoberto'}
STAT_NAMES={'hp':'HP','attack':'Ataque','defense':'Defesa','special':'Especial','special-attack':'Ataque Especial','special-defense':'Defesa Especial','speed':'Velocidade'}
SPECIAL = {'fire','water','grass','electric','psychic','ice','dragon','dark'}
GROUPS={**auditor.GROUPS,'legends-za':'za'}
EDITION={k:g for g,ks in GROUPS.items() for k in ks.split()}
EDITION['legends-za']='legends-za'  # legacy key for audit only
GAME_EXTRA={'legends-za':('Pokémon Legends: Z-A','IX','Nintendo Switch / Switch 2'),'sword':('Pokémon Sword','VIII','Nintendo Switch'),'shield':('Pokémon Shield','VIII','Nintendo Switch'),'scarlet':('Pokémon Scarlet','IX','Nintendo Switch'),'violet':('Pokémon Violet','IX','Nintendo Switch'),'legends-arceus':('Pokémon Legends: Arceus','VIII','Nintendo Switch'),'za':('Pokémon Legends: Z-A','IX','Nintendo Switch / Switch 2')}
VERSION_NAMES={'rb':{'red','blue'},'red-jp':{'red-japan'},'green-jp':{'green-japan'},'blue-jp':{'blue-japan'},'black2':{'black-2'},'white2':{'white-2'},'heartgold':{'heartgold'},'soulsilver':{'soulsilver'},'firered':{'firered'},'leafgreen':{'leafgreen'},'za':{'legends-za'}}
SPRITE_GROUP={}
PDEX_REGION={'red-blue':['kanto'],'red-green-japan':['kanto'],'blue-japan':['kanto'],'yellow':['kanto'],'gold-silver':['original-johto'],'crystal':['original-johto'],'ruby-sapphire':['hoenn'],'emerald':['hoenn'],'firered-leafgreen':['kanto'],'diamond-pearl':['original-sinnoh'],'platinum':['extended-sinnoh'],'heartgold-soulsilver':['updated-johto'],'black-white':['original-unova'],'black-2-white-2':['updated-unova'],'x-y':['kalos-central','kalos-coastal','kalos-mountain'],'omega-ruby-alpha-sapphire':['updated-hoenn'],'sun-moon':['original-alola'],'ultra-sun-ultra-moon':['updated-alola'],'lets-go-pikachu-lets-go-eevee':['letsgo-kanto'],'sword-shield':['galar','isle-of-armor','crown-tundra'],'brilliant-diamond-shining-pearl':['original-sinnoh'],'legends-arceus':['hisui'],'scarlet-violet':['paldea','kitakami','blueberry'],'legends-za':['lumiose','hyperspace-lumiose']}
METHOD={'level-up':'level','machine':'tm','egg':'egg','tutor':'tutor'}
METHODS=('level','evolution','tm','tr','egg','tutor','other')
def iso(): return datetime.now(timezone.utc).isoformat()
def day(): return datetime.now(timezone.utc).strftime('%d/%m/%Y')
def write_json(path,d):
    path.parent.mkdir(parents=True,exist_ok=True)
    t=path.with_suffix(path.suffix+'.tmp')
    t.write_text(json.dumps(d,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    t.replace(path)
def digest(b): return hashlib.sha256(b).hexdigest()
def git_show(ref,path):
    x=subprocess.run(['git','show',f'{ref}:{path}'],cwd=ROOT,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL)
    return x.stdout if x.returncode==0 else None
def api_name(v): return v.get('name') if isinstance(v,dict) else None
def id_of(url): return int(url.rstrip('/').rsplit('/',1)[1])
def title(s): return str(s).replace('-',' ').title()
def label(v, mapping): return mapping.get(v,title(v)) if v else None
def number(x): return int(x) if x not in (None,'') else None
def display_metric(v,unit): return f'{v/10:.1f}'.replace('.',',')+' '+unit if v is not None else None
def source_value(v): return v if v is not None else '—'
class Sources:
    def __init__(self, path): self.path=path; self.used={}
    def bytes(self,url):
        key=digest(url.encode());p=self.path/(key+'.data')
        if not p.exists():
            last=None
            for i in range(3):
                try:
                    with urlopen(Request(url,headers={'User-Agent':'dexHP-production/1.0','Accept':'*/*'}),timeout=30) as r:
                        data=r.read(15_000_001)
                        if len(data)>15_000_000: raise ValueError('Fonte muito grande')
                    p.parent.mkdir(parents=True,exist_ok=True); t=p.with_suffix('.tmp');t.write_bytes(data);t.replace(p);break
                except (HTTPError,URLError,TimeoutError) as e:
                    last=e
                    if isinstance(e,HTTPError) and e.code in (403,404): raise
                    time.sleep(i+1)
            else: raise RuntimeError(f'{url}: {last}')
        data=p.read_bytes()
        self.used[url]={'sha256':digest(data),'bytes':len(data)}
        return data
    def json(self,url): return json.loads(self.bytes(url))
    def api(self,path): return self.json(API+path.strip('/')+'/')
    def table(self,name): return list(csv.DictReader(io.StringIO(self.bytes(CSV+name+'.csv').decode('utf-8-sig'))))

class Tables:
    def __init__(self,s):
        self.groups={r['identifier']:r for r in s.table('version_groups')}
        self.order={int(r['id']):int(r['order'] or 0) for r in self.groups.values()}
        self.moves={int(r['id']):r for r in s.table('moves')}
        self.names={int(r['move_id']):r['name'] for r in s.table('move_names') if r['local_language_id']=='9'}
        self.types={int(r['id']):r['identifier'] for r in s.table('types')}
        self.items={int(r['id']):r['identifier'] for r in s.table('items')}
        self.changes=defaultdict(list)
        for r in s.table('move_changelog'): self.changes[int(r['move_id'])].append(r)
        self.machines=defaultdict(list)
        for r in s.table('machines'):
            n=self.items.get(int(r['item_id']),'').upper()
            if re.fullmatch(r'(TM|HM|TR)\d+',n): self.machines[(int(r['version_group_id']),int(r['move_id']))].append(n)
        self.eff={(int(r['damage_type_id']),int(r['target_type_id'])):int(r['damage_factor']) for r in s.table('type_efficacy')}
        self.eff_past=defaultdict(list)
        for r in s.table('type_efficacy_past'): self.eff_past[(int(r['damage_type_id']),int(r['target_type_id']))].append((int(r['generation_id']),int(r['damage_factor'])))
        self.type_gen={int(r['id']):int(r['generation_id']) for r in s.table('types')}
        self.shapes={r['identifier']:int(r['id']) for r in s.table('pokemon_shapes')}
        self.exp={int(r['growth_rate_id']):int(r['experience']) for r in s.table('experience') if r['level']=='100'}
    def prop(self,mid,group):
        m=self.moves[mid].copy(); gid=int(self.groups[group]['id']); order=self.order[gid]
        for c in sorted(self.changes[mid],key=lambda r:self.order.get(int(r['changed_in_version_group_id']),-1),reverse=True):
            if self.order.get(int(c['changed_in_version_group_id']),-1)>order:
                for k,v in c.items():
                    if k in m and v!='': m[k]=v
        # Independently documented historical exceptions from previous dexH!P audit.
        gen=int(self.groups[group]['generation_id'])
        if m['identifier']=='rest' and gen<=8: m['pp']='10'
        if m['identifier']=='mimic' and gen==1: m['accuracy']='100'
        t=self.types[int(m['type_id'])]
        cls=int(m['damage_class_id'])
        category='Status' if cls==1 else ('Especial' if (t in SPECIAL if gen<4 else cls==3) else 'Físico')
        return {'name':self.names.get(mid,title(m['identifier'])),'type':label(t,TYPES),'category':category,'power':source_value(number(m['power'])),'accuracy':source_value(number(m['accuracy'])),'pp':source_value(number(m['pp']))}
    def moveset(self,p,group,gaps):
        out={k:[] for k in METHODS}; seen=set();gid=int(self.groups[group]['id'])
        for m in p['moves']:
            mid=id_of(m['move']['url'])
            for x in m['version_group_details']:
                if api_name(x['version_group'])!=group: continue
                method=api_name(x['move_learn_method']); level=x['level_learned_at']
                k=METHOD.get(method,'other')
                if method=='level-up' and level==0:k='evolution'
                if mid not in self.moves:
                    gaps.add(f'{group}: golpe sem catálogo {mid}');continue
                if k=='tm':
                    machines=self.machines.get((gid,mid),[])
                    if not machines: gaps.add(f'{group}: máquina sem código {mid}');machines=[None]
                else: machines=[None]
                for machine in machines:
                    key='tr' if machine and machine.startswith('TR') else k
                    sig=(key,mid,level if key=='level' else None,machine,method)
                    if sig in seen:continue
                    seen.add(sig)
                    r=self.prop(mid,group);r['method']=key
                    if key=='level':r['level']=level
                    if machine:r['machine']=machine
                    if key=='other':r['note']='Método da fonte: '+method
                    if group=='legends-za':
                        # Traditional parameters do not represent Z-A.
                        r.pop('pp',None);r.pop('accuracy',None);r.pop('power',None)
                        if x.get('enhancement_level') is not None:r['plus_level']=x['enhancement_level']
                        gaps.add('Legends: Z-A: potência/recarga/Plus/Alfa exigem fonte específica')
                    out[key].append(r)
        for k,rows in out.items(): rows.sort(key=lambda r:(r.get('level',0),r.get('machine',''),r['name']))
        return out
    def defenses(self,types,gen):
        ids=[i for i,n in self.types.items() if n in types];out=[]
        for i,n in self.types.items():
            if i not in self.type_gen or self.type_gen[i]>gen or n not in TYPES:continue
            val=1
            for j in ids:
                past=sorted((g,f) for g,f in self.eff_past[(i,j)] if g>=gen)
                val*= (past[0][1] if past else self.eff.get((i,j),100))/100
            if val!=1:out.append({'type':TYPES[n],'multiplier':{0:'0×',.25:'¼×',.5:'½×',2:'2×',4:'4×'}.get(val,str(val)+'×'),'note':'Imunidade' if val==0 else 'Fraqueza' if val>1 else 'Resistência'})
        return out

def past_value(p,field,gen,current):
    rows=sorted(((id_of(x['generation']['url']),x[current]) for x in p.get(field,[]) if id_of(x['generation']['url'])>=gen),key=lambda x:x[0])
    return rows[0][1] if rows else p[current]
def abilities_for(p,gen):
    slots={x['slot']:x for x in p['abilities']}
    for row in sorted(p.get('past_abilities',[]),key=lambda d:id_of(d['generation']['url']),reverse=True):
        if id_of(row['generation']['url'])>=gen:
            for x in row['abilities']:
                if x['ability'] is None:slots.pop(x['slot'],None)
                else:slots[x['slot']]=x
    return [slots[k] for k in sorted(slots)] if gen>=3 else []
def stats_for(p,gen):
    st={api_name(x['stat']):x for x in p['stats']}
    # A past entry can contain just the changed stat: apply per stat, not whole array.
    for x in sorted(p.get('past_stats',[]),key=lambda d:id_of(d['generation']['url']),reverse=True):
        if id_of(x['generation']['url'])>=gen:
            for v in x['stats']:st[api_name(v['stat'])]=v
    keys=['hp','attack','defense','special','speed'] if gen==1 else ['hp','attack','defense','special-attack','special-defense','speed']
    return [st.get(k,{}).get('base_stat') for k in keys],[STAT_NAMES[k] for k in keys],None if gen<=2 else [st.get(k,{}).get('effort') for k in keys]
def groups_of(p): return {api_name(x['version_group']) for m in p['moves'] for x in m['version_group_details']}
def sprite_for(p,group,gen,key=None):
    v=p['sprites'].get('versions',{}).get('generation-'+ROMAN[gen].lower(),{}).get(key if group=='gold-silver' and key in ('gold','silver') else SPRITE_GROUP.get(group,group),{})
    if not isinstance(v,dict):v={}
    anim=v.get('animated') or {};front=anim.get('front_default') or v.get('front_transparent') or v.get('front_default')
    shiny=anim.get('front_shiny') or v.get('front_shiny_transparent') or v.get('front_shiny')
    return {'sprite':front,'sprite_shiny':shiny,'sprite_female':anim.get('front_female') or v.get('front_female'),'sprite_shiny_female':anim.get('front_shiny_female') or v.get('front_shiny_female')}

def form_name(slug,form):
    if form==slug:return title(slug)
    if form==slug+'-alola':return title(slug)+' de Alola'
    if form==slug+'-totem-alola':return title(slug)+' de Alola dominante'
    if form==slug+'-galar':return title(slug)+' de Galar'
    if form==slug+'-hisui':return title(slug)+' de Hisui'
    if form==slug+'-paldea':return title(slug)+' de Paldea'
    if form==slug+'-mega':return 'Mega '+title(slug)
    if form.startswith(slug+'-mega-'):return 'Mega '+title(slug)+' '+form.rsplit('-',1)[1].upper()
    if form==slug+'-gmax':return title(slug)+' Gigantamax'
    return title(form)
def flavor(sp,key,group):
    versions=VERSION_NAMES.get(key,{key})
    entries=[x for x in sp.get('flavor_text_entries',[]) if api_name(x['version']) in versions]
    for lang in ('pt-BR','pt-br','pt'):
        for x in entries:
            if api_name(x['language'])==lang:
                value=' '.join(x['flavor_text'].split())
                return value
    return None
def chain_rows(chain):
    rows=[]
    def visit(n):
        sp=n['species'];details=n.get('evolution_details',[])
        minlevel=next((x.get('min_level') for x in details if x.get('min_level') is not None),None)
        rows.append({'name':title(sp['name']),'number':id_of(sp['url']),'method':f'Lv.{minlevel}' if minlevel is not None else None,'level':minlevel})
        for ch in n.get('evolves_to',[]):visit(ch)
    visit(chain['chain']);return rows

def file_record(ref,slug): return git_show(ref,'pokemon/'+slug+'.json') if ref else None
def make_draft(sp,variants,chain,encounters,t,gameinfo,gaps):
    slug=sp['name'];n=sp['id'];p=next(x for x in variants if x['is_default']);name=title(slug)
    jp=next((x['name'] for x in sp['names'] if api_name(x['language'])=='ja'),None)
    romaji=next((x['name'] for x in sp['names'] if api_name(x['language']) in ('ja-roma','roomaji')),None)
    en=next((x['genus'] for x in sp['genera'] if api_name(x['language'])=='en'),None)
    type_names=[api_name(x['type']) for x in p['types']]
    typ=[label(x,TYPES) for x in type_names]
    gender=sp['gender_rate'];rate={'male':(8-gender)*12.5,'female':gender*12.5} if gender>=0 else {'male':0,'female':0,'genderless':True}
    shape=api_name(sp.get('shape'));shapeid=t.shapes.get(shape);body=f'Body{shapeid:02}.webp' if shapeid else None
    footprint=f'F{n:04}.png';source=f'https://github.com/pret/pokeemerald/blob/master/graphics/pokemon/{slug}/footprint.png' if n<=386 else None
    lineage=chain_rows(chain);loc=next(i for i,x in enumerate(lineage) if x['number']==n)
    names=[x['name'] for x in lineage]
    # Branching chains/alternate triggers remain in raw evidence; do not infer linear edges.
    pre=api_name(sp.get('evolves_from_species'));children=[]
    def collect(node):
        if node['species']['name']==slug: children.extend(node.get('evolves_to',[]))
        for c in node.get('evolves_to',[]):collect(c)
    collect(chain['chain'])
    evfrom=title(pre) if pre else 'Estágio inicial da linha evolutiva'
    evto=', '.join(title(c['species']['name']) for c in children) if children else 'Estágio final da linha evolutiva'
    d={'schema':1,'species':slug,'name':name,'number':f'{n:04}','evolution_line':lineage,'japanese':{'kanji':jp,'romaji':romaji,'spelling':romaji},'types':typ,'species_name':en,'height':display_metric(p['height'],'m'),'weight':display_metric(p['weight'],'kg'),'capture_rate':sp['capture_rate'],'egg_cycles':sp['hatch_counter'],'egg_groups':[label(api_name(x),EGGS) for x in sp['egg_groups']],'gender_ratio':rate,'growth_rate':label(api_name(sp['growth_rate']),GROWTH),'pokedex_color':label(api_name(sp['color']),COLORS),'debut_generation':ROMAN[id_of(sp['generation']['url'])],'experience_at_level_100':t.exp.get(id_of(sp['growth_rate']['url'])),'pokedex_habitat':{'name':label(api_name(sp.get('habitat')),HABITATS),'description':None},'concept_origin':{'title':'Conceito e origem','designer':{'label':'Design original','name':None,'description':None},'form_designers':[],'curiosity':None,'origin':[]},'morphology':{'body_shape':{'label':'Formato corporal','slug':'body-shape','name':SHAPES.get(shape),'official_category':shape,'description':SHAPES.get(shape),'icon':{'name':body,'url':OWN+'pokemon/media/body/'+body,'alt':'Formato corporal de '+name} if body else None},'footprint':{'label':'Pegada da Pokédex','slug':'footprint','name':'Pegada de '+name,'description':'Original histórico a verificar.','source':source,'status':'pending','icon':{'name':footprint,'url':source.replace('github.com','raw.githubusercontent.com').replace('/blob/','/') if source else None,'alt':'Pegada de '+name}}},'records':{},'unavailable_games':[],'spin_off_games':{'entries':[]},'media_appearances':{'title':'Aparições em outras mídias','lead':'Inventário editorial pendente.','anime':[],'films':[],'animations':[],'manga':[]}}
    gaps.update(['Inventário de mídias e spin-offs; traduções oficiais PT/EN/JP','Conceito, origem, biologia e crédito individual','Disponibilidade, números regionais e textos por edição; formas especiais e sprites específicos','Métodos especiais e legalidade de transferências; parâmetros históricos exigem fonte independente','Teste visual e aprovação editorial antes de integrar'])
    for key,group in EDITION.items():
        if key=='legends-za':continue
        relevant=[x for x in variants if group in groups_of(x)]
        if not relevant:continue
        if group not in t.groups or key not in gameinfo:
            gaps.add('Edição sem metadados: '+key);continue
        gen=int(t.groups[group]['generation_id']);gname,roman,console=gameinfo[key]
        default=next((x for x in relevant if x['is_default']),relevant[0])
        def unit(v):
            tys=[api_name(x['type']) for x in past_value(v,'past_types',gen,'types')]
            st,statnames,ev=stats_for(v,gen)
            ability=abilities_for(v,gen)
            ab='Não aplicável nesta edição' if gen<=2 else ', '.join(title(api_name(x['ability']))+(' (oculta)' if x['is_hidden'] else '') for x in ability if x['ability'])
            sprites=sprite_for(v,group,gen,key)
            if not sprites['sprite']:gaps.add(key+': sprite específico ausente ('+v['name']+')')
            if gen==1:
                sprites['sprite_shiny']=None  # shiny histórico não existe; fallback editorial somente
            if group=='sun-moon':gaps.add('Sun/Moon: sprite de grupo VII exige confirmação de versão')
            if group in ('red-green-japan','blue-japan'):gaps.add('Sprites japoneses exigem confirmação da edição')
            if group=='legends-za':gaps.add('Sprite animado específico Z-A exige fonte visual')
            return {'name':form_name(slug,v['name']),'api_slug':v['name'],'types':[label(x,TYPES) for x in tys],'stats':st,'stat_names':statnames,'ev_yield':None if group.startswith('lets-go') else ev,'abilities':ab,'height':display_metric(v['height'],'m'),'weight':display_metric(v['weight'],'kg'),'defenses':t.defenses(tys,gen),'moves_by_method':t.moveset(v,group,gaps),**sprites}
        u=unit(default)
        forms=[unit(v) for v in relevant]; 
        for f in forms:f['detail']='Dados estruturados da forma; disponibilidade e parâmetros históricos a confirmar.'
        entries=[]
        for row in encounters.get(default['name'],[]):
            for e in row.get('version_details',[]):
                if api_name(e['version']) not in VERSION_NAMES.get(key,{key}):continue
                for a in e['encounter_details']:
                    entries.append({'location':title(api_name(row['location_area'])),'method':title(api_name(a['method'])),'details':f"Nível {a['min_level']}–{a['max_level']} · chance {a['chance']}%"})
        dexes=[r for r in sp['pokedex_numbers'] if api_name(r['pokedex']) in PDEX_REGION.get(group,[])]
        pd=' / '.join(title(api_name(r['pokedex']))+f" #{r['entry_number']:03}" for r in dexes) or None
        r={'game_name':gname,'gen':roman,'console':console,'evolves_from':evfrom,'evolves_to':evto,'review_status':'partial','stats':u['stats'],'stat_names':u['stat_names'],'types':u['types'],'abilities':u['abilities'],'breeding':', '.join(d['egg_groups']) if gen>=2 and not group.startswith('lets-go') and group not in ('legends-arceus','legends-za') else 'Não há reprodução nesta edição.','pokedex_entry':flavor(sp,key,group),'ev_yield':u['ev_yield'],'pokedex_number':pd,'sprite':u['sprite'],'sprite_shiny':u['sprite_shiny'],'forms':forms,'defenses':u['defenses'],'obtaining':'Encontros documentados na fonte estruturada; outros métodos em revisão.' if entries else 'Obtenção em revisão; fonte estruturada sem encontros nesta edição.','encounters':entries,'moves_by_method':u['moves_by_method'],'learnset_notes':'Métodos estruturados por grupo de versão; vazios não certificam ausência; não publicar sem revisão.','last_review':day(),'api_slug':u['api_slug']}
        d['records'][key]=r
    known_groups={g for v in variants for g in groups_of(v)}
    for g in sorted(known_groups-set(GROUPS)):
        gaps.add('Grupo fora do mapa principal (ver spin-offs/métodos especiais): '+g)
    d['audit']={'status':'partial','review_date':day(),'notes':'Rascunho técnico gerado por dexH!P Production Engine. Não certificado para publicação.','sources':[API+'pokemon-species/'+str(n)+'/',API+'pokemon/'+str(p['id'])+'/',CSV+'moves.csv'],'pending_verification':sorted(gaps),'form_review':{'status':'pending','source':API+'pokemon-species/'+str(n)+'/','forms':[form_name(slug,v['name']) for v in variants if not v['is_default']]}}
    return d

def prepare_footprint(d,out,ref,gaps):
    slug=d['species'];fp=d.get('morphology',{}).get('footprint') or {}
    target=out/'pokemon'/(slug+'.json');write_json(target,d)
    if fp.get('status')=='absent':return 'documented_absent'
    name='F'+d['number']+'.png'
    dest=out/'pokemon/media/footprints'/name
    if fp.get('status')=='present' and fp.get('icon',{}).get('url')==OWN+'pokemon/media/footprints/'+name:
        raw=git_show(ref,'pokemon/media/footprints/'+name) if ref else None
        if raw:
            dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(raw);return 'reused'
    canonical=f'https://github.com/pret/pokeemerald/blob/master/graphics/pokemon/{slug}/footprint.png'
    if fp.get('source')!=canonical:return 'source_review_required'
    (out/'scripts').mkdir(exist_ok=True);shutil.copyfile(ROOT/'scripts/footprints.cjs',out/'scripts/footprints.cjs')
    url=canonical.replace('github.com','raw.githubusercontent.com').replace('/blob/','/')
    r=subprocess.run(['node',str(out/'scripts/footprints.cjs'),'--prepare',slug,'--url',url,'--source',canonical,'--white-background'],capture_output=True,text=True,timeout=40)
    shutil.rmtree(out/'scripts')
    if r.returncode:
        gaps.add('Pegada: '+r.stderr.strip());return 'source_review_required'
    updated=json.loads(target.read_text());updated['morphology']['footprint']['description']='Pegada histórica de Pokémon Emerald, preparada em PNG transparente.'
    d['morphology']['footprint']=updated['morphology']['footprint'];write_json(target,d);return 'prepared'

def source_audit(d,variants,source):
    byslug={v['name']:v for v in variants};default=next(v['name'] for v in variants if v['is_default']);results=[];ind={}
    for key,r in d['records'].items():
        group=EDITION.get(key);units=[(r.get('api_slug',default),r['moves_by_method'])]
        for f in r.get('forms',[]):
            if 'moves_by_method' not in f:continue
            fslug=f.get('api_slug')
            if not fslug:
                names={form_name(d['species'],v):v for v in byslug};fslug=names.get(f['name'])
            if (fslug,f['moves_by_method']) not in units:units.append((fslug,f['moves_by_method']))
        for slug,moves in units:
            row={'edition':key,'form':slug,'group':group}
            if slug not in byslug or not group:row['status']='unmapped'
            else:
                row.update(auditor.compare(moves,byslug[slug],group));row['status']='source_empty' if not row['expected'] else 'difference' if row['missing'] or row['extra'] else 'match'
            if r['gen'] not in ind:
                try:
                    parser=auditor.DBMoves();gen=next(k for k,v in ROMAN.items() if v==r['gen'])
                    url=f"https://pokemondb.net/pokedex/{d['species']}/moves/{gen}"
                    parser.feed(source.bytes(url).decode('utf-8'))
                    if not parser.moves:raise ValueError('Tabela sem golpes')
                    ind[r['gen']]=parser.moves
                except Exception as e:ind[r['gen']]=str(e)
            db=ind[r['gen']]
            row['independent_generation_triage']={'error':db} if isinstance(db,str) else {'not_seen':sorted({name for _,name,_ in auditor.local_rows(moves)}-db)}
            results.append(row)
    return results

def technical_review(d,variants,t,folder):
    """Compare historical fields against source data, without erasing curated exceptions."""
    findings=[]
    slug=d['species']
    for edition,r in d['records'].items():
        group=EDITION.get(edition)
        if not group or group not in t.groups:continue
        gen=int(t.groups[group]['generation_id'])
        eligible=[v for v in variants if group in groups_of(v)]
        def compare(unit,v,path):
            if not v:return
            stats,names,ev=stats_for(v,gen)
            types=[label(api_name(x['type']),TYPES) for x in past_value(v,'past_types',gen,'types')]
            candidates={'stats':stats,'stat_names':names,'types':types}
            if gen>=3 and group not in ('lets-go-pikachu-lets-go-eevee','legends-arceus','legends-za'):candidates['ev_yield']=ev
            candidates['defenses']=t.defenses([api_name(x['type']) for x in past_value(v,'past_types',gen,'types')],gen)
            for k,value in candidates.items():
                if k=='defenses':
                    a={x['type']:x['multiplier'] for x in unit.get(k,[]) or []}
                    b={x['type']:x['multiplier'] for x in value}
                    if a==b:continue
                elif unit.get(k)==value:continue
                findings.append({'path':path+'.'+k,'current':unit.get(k),'expected':value,'status':'review_required'})
            for k,value in sprite_for(v,group,gen,edition).items():
                if not value or not unit.get(k) or unit[k]==value:continue
                findings.append({'path':path+'.'+k,'current':unit[k],'expected':value,'status':'visual_review_required'})
        base=next((v for v in eligible if v['is_default']),None)
        compare(r,base,'records.'+edition)
        for i,f in enumerate(r.get('forms',[])):
            v=next((x for x in eligible if f.get('api_slug')==x['name'] or f.get('name')==form_name(slug,x['name'])),None)
            compare({**r,**f} if v and v['is_default'] else f,v,f'records.{edition}.forms.{i}')
    write_json(folder/'technical-diff.json',{'species':slug,'findings':findings})
    return len(findings)

def quality_report(target,folder,slug):
    # The same validator as the production gate, without publishing any candidate.
    js="""const fs=require('fs'),p=require('path');const [root,folder,target,slug]=process.argv.slice(1);
    const v=require(p.join(root,'scripts/validate_pokemon.cjs')).validate;
    const s=JSON.parse(fs.readFileSync(p.join(root,'pokemon-schema.json')));
    const exists=x=>!x.includes('..')&&[folder,root].some(r=>fs.existsSync(p.join(r,x))&&fs.statSync(p.join(r,x)).isFile());
    const r=v(JSON.parse(fs.readFileSync(target)),s,exists,slug);
    console.log(JSON.stringify({blocking:[...r.errors],warnings:[...r.warnings]}));"""
    proc=subprocess.run(['node','-e',js,str(ROOT),str(folder),str(target),slug],capture_output=True,text=True,timeout=40)
    if proc.returncode:raise RuntimeError('Validação de candidato: '+proc.stderr)
    q=json.loads(proc.stdout);write_json(folder/'quality.json',q)
    return {'blocking':len(q['blocking']),'warnings':len(q['warnings'])}

def seo(d,folder):
    name=d['name'];slug=d['species'];num=d['number']
    desc=f'{name} na Pokédex: tipos, atributos, evoluções, fraquezas, golpes e localizações por jogo. Guia completo em português na dexH!P.'
    if len(desc)>150:desc=f'{name} na dexH!P: atributos, tipos, golpes, evoluções e localizações por jogo. Guia em português.'
    write_json(folder/'seo.json',{'status':'draft_only','title':f'{name} #{num} | Pokédex Nacional do Hey!Pikachu','slug':f'pokemon-{slug}-pokedex','description':desc,'cover_filename':f'{slug}-pokedex-completa-dexhp-heypikachu.webp','note':'Abrir JSON no Gerador SEO V7; usar capa real do Blogger. Não publicar rascunho.'})

def run_one(n,args,source,tables,gameinfo):
    sp=source.api(f'pokemon-species/{n}');slug=sp['name'];folder=args.output/'species'/f'{n:04}-{slug}';target=folder/'pokemon'/f'{slug}.json'
    if sp['id']!=n:raise ValueError('Identidade nacional divergente')
    if not re.fullmatch('[a-z0-9-]+',slug):raise ValueError('Slug inválido')
    report=folder/'report.json'
    if report.exists() and target.exists() and (folder/'quality.json').exists() and (folder/'publication-status.json').exists() and not args.refresh:
        prior=json.loads(report.read_text())
        if prior.get('input_sha')==args.input_sha and prior.get('candidate_sha256')==digest(target.read_bytes()) and prior.get('engine_sha')==args.engine_sha and prior.get('state') in ('existing_reused','draft_generated') and not prior.get('editorial',{}).get('source_errors'):
            if prior.get('footprint') in ('prepared','reused'):
                fp=folder/'pokemon/media/footprints'/f'F{n:04}.png'
                if not fp.exists() or prior.get('footprint_sha256')!=digest(fp.read_bytes()): prior=None
            if prior:
                print(f'{n:04} {slug}: checkpoint reutilizado');return prior
    # Main files cannot be overwritten by this pipeline. A published entry is skipped.
    if n not in args.review_published and (str(n) in args.published or f'{n:04}' in args.published or slug in args.published):
        return {'number':n,'species':slug,'state':'published_skipped','input_sha':args.input_sha}
    data_ref=next((ref for ref in [args.ref,*args.fallback_ref,'HEAD'] if file_record(ref,slug)),None)
    raw=file_record(data_ref,slug)
    variants=[source.api('pokemon/'+str(id_of(v['pokemon']['url']))) for v in sp['varieties']]
    gaps=set()
    if raw:
        d=json.loads(raw)
        if d['number']!=f'{n:04}' or d['species']!=slug:raise ValueError('Identidade do JSON existente divergente')
        state='existing_reused'
    else:
        chain=source.api('evolution-chain/'+str(id_of(sp['evolution_chain']['url'])))
        enc={}
        for v in variants:
            try: enc[v['name']]=source.api('pokemon/'+str(v['id'])+'/encounters')
            except Exception as e:gaps.add('Encontros: '+v['name']+' '+str(e))
        write_json(folder/'evidence/species.json',sp);write_json(folder/'evidence/evolution.json',chain);write_json(folder/'evidence/encounters.json',enc)
        d=make_draft(sp,variants,chain,enc,tables,gameinfo,gaps);state='draft_generated'
    write_json(folder/'evidence/species.json',sp)
    write_json(folder/'evidence/varieties.json',variants)
    write_json(target,d)
    foot=prepare_footprint(d,folder,data_ref or 'HEAD',gaps)
    # Use the main branch asset if an older data branch references it but lacks the binary.
    if foot=='source_review_required' and data_ref and data_ref!='HEAD':foot=prepare_footprint(d,folder,'HEAD',gaps)
    editorial_report=editorial.evidence(d,sp,source,folder,write_json)
    if editorial_report['source_errors']:gaps.add('Fonte editorial indisponível: '+', '.join(editorial_report['source_errors']))
    technical_flags=technical_review(d,variants,tables,folder)
    audit=source_audit(d,variants,source)
    if state=='draft_generated':
        d['audit']['pending_verification']=sorted(gaps);write_json(target,d)
    write_json(target,d)
    quality=quality_report(target,folder,slug)
    # A research worklist is not a fabricated media inventory.
    write_json(folder/'research.json',{'species':slug,'review_required':True,'links_to_consult':{'bulbapedia':f'https://bulbapedia.bulbagarden.net/wiki/{quote(d["name"])}_(Pok%C3%A9mon)','serebii':f'https://www.serebii.net/pokedex-sv/{slug}/','pokemondb':f'https://pokemondb.net/pokedex/{slug}'},'sections':['anime','films','animations','manga','spin_off_games','concept_origin','special_moves','historical_parameters','sprite_availability']})
    fp=folder/'pokemon/media/footprints'/f'F{n:04}.png'
    result={'number':n,'species':slug,'state':state,'editorial_ready':False,'input_sha':args.input_sha,'engine_sha':args.engine_sha,'candidate_sha256':digest(target.read_bytes()),'footprint':foot,'footprint_sha256':digest(fp.read_bytes()) if fp.exists() else None,'records':len(d['records']),'moves':sum(sum(len(a) for a in r['moves_by_method'].values()) for r in d['records'].values()),'quality':quality,'editorial':editorial_report,'technical_flags':technical_flags,'data_ref':data_ref,'audit':audit,'source_match_count':sum(x['status']=='match' for x in audit),'source_row_count':len(audit),'independent_triage_flags':sum(bool(x['independent_generation_triage'].get('error') or x['independent_generation_triage'].get('not_seen')) for x in audit),'pending':sorted(set(d.get('audit',{}).get('pending_verification',[]))|gaps),'source_urls':source.used.copy()}
    receipt_path=ROOT/'editorial-reviews'/f'{slug}.json'
    receipt=json.loads(receipt_path.read_text()) if receipt_path.exists() else None
    status=editorial.approval(d,quality,result,receipt)
    result['editorial_ready']=status['ready'];result['publication']=status
    write_json(folder/'publication-status.json',status)
    editorial.blogger(d,folder,(ROOT/'templates/blogger-card.html').read_text(),write_json,status['ready'])
    write_json(report,result);print(f'{n:04} {slug}: {state}, {result["records"]} edições, {result["moves"]} entradas base, pegada {foot}, quality {result["quality"]["blocking"]} bloqueios, matches {sum(x["status"]=="match" for x in audit)}/{len(audit)}')
    return result

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--start',type=int,required=True);p.add_argument('--end',type=int,required=True);p.add_argument('--ref',default='HEAD');p.add_argument('--output',type=Path,default=Path('dex-batch'));p.add_argument('--cache',type=Path,default=Path('.dex-source-cache'));p.add_argument('--refresh',action='store_true');p.add_argument('--review-published',type=int,nargs='*',default=[]);p.add_argument('--fallback-ref',action='append',default=[]);args=p.parse_args()
    if not 1<=args.start<=args.end<=2000 or args.end-args.start>=20:p.error('Intervalo de 1 a 20 Pokémon; números 1–2000')
    args.output=args.output.resolve();args.cache=args.cache.resolve()
    if args.refresh:args.cache=args.cache / ('refresh-'+datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S'))
    args.input_sha=subprocess.check_output(['git','rev-parse',args.ref],cwd=ROOT,text=True).strip();args.ref=args.input_sha
    args.fallback_ref=[subprocess.check_output(['git','rev-parse',ref],cwd=ROOT,text=True).strip() for ref in args.fallback_ref]
    args.engine_sha=digest(b''.join(p.read_bytes() for p in (Path(__file__),ROOT/'scripts/dex_editorial.py',ROOT/'templates/blogger-card.html',ROOT/'scripts/audit_dex_production.py',ROOT/'pokemon-schema.json',ROOT/'scripts/validate_pokemon.cjs'))+json.dumps({'refs':args.fallback_ref,'review':args.review_published},sort_keys=True).encode()+b''.join(p.read_bytes() for p in sorted((ROOT/'editorial-reviews').glob('*.json'))))
    args.published=json.loads((ROOT/'hp-dex/registry.json').read_text())['pokemon'];args.published={k for k,v in args.published.items() if v.get('published')}
    s=Sources(args.cache);tables=Tables(s)
    sample=json.loads((ROOT/'pokemon/pidgeot.json').read_text());gameinfo={k:(r['game_name'],r['gen'],r['console']) for k,r in sample['records'].items()};gameinfo.update(GAME_EXTRA)
    summary={'schema':1,'input_sha':args.input_sha,'engine_sha':args.engine_sha,'range':[args.start,args.end],'updated_at':iso(),'items':[],'editorial_ready':False}
    for n in range(args.start,args.end+1):
        try:result=run_one(n,args,s,tables,gameinfo)
        except Exception as e:
            result={'number':n,'state':'error','error':str(e)};print(f'{n:04}: ERRO {e}',file=sys.stderr)
        summary['items'].append({k:v for k,v in result.items() if k not in ('audit','source_urls')})
        write_json(args.output/'batch-report.json',summary)
    return 1 if any(x['state']=='error' for x in summary['items']) else 0
if __name__=='__main__':sys.exit(main())
