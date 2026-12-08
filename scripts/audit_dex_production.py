#!/usr/bin/env python3
"""Auditoria reproduzível de learnsets: não altera fichas nem certifica dados não verificados."""
import argparse, json, re, subprocess, sys, unicodedata, unittest, shutil
from pathlib import Path
from urllib.request import Request, urlopen
from collections import defaultdict
from html.parser import HTMLParser

GROUPS = {
    'red-blue':'rb', 'red-green-japan':'red-jp green-jp', 'blue-japan':'blue-jp', 'yellow':'yellow',
    'gold-silver':'gold silver', 'crystal':'crystal', 'ruby-sapphire':'ruby sapphire',
    'emerald':'emerald', 'firered-leafgreen':'firered leafgreen',
    'diamond-pearl':'diamond pearl', 'platinum':'platinum', 'heartgold-soulsilver':'heartgold soulsilver',
    'black-white':'black white', 'black-2-white-2':'black2 white2',
    'x-y':'x y', 'omega-ruby-alpha-sapphire':'omega-ruby alpha-sapphire',
    'sun-moon':'sun moon', 'ultra-sun-ultra-moon':'ultra-sun ultra-moon',
    'lets-go-pikachu-lets-go-eevee':'lets-go-pikachu lets-go-eevee',
    'sword-shield':'sword shield', 'brilliant-diamond-shining-pearl':'brilliant-diamond shining-pearl',
    'legends-arceus':'legends-arceus', 'scarlet-violet':'scarlet violet', 'legends-za':'legends-za',
}
EDITION = {k:g for g,keys in GROUPS.items() for k in keys.split()}
METHOD = {'level-up':'level','egg':'egg','tutor':'tutor','machine':'machine'}
def norm(s):
    return re.sub(r'[^a-z0-9]', '', unicodedata.normalize('NFKD', s).lower())

def get_json(url):
    with urlopen(Request(url, headers={'User-Agent':'dexHP-audit/1.0','Accept':'application/json'}), timeout=35) as response:
        return json.load(response)

class DBMoves(HTMLParser):
    def __init__(self):
        super().__init__()
        self.table_depth=0
        self.moves=set()
    def handle_starttag(self, tag, attrs):
        if tag=='table': self.table_depth+=1
        if tag=='a' and self.table_depth:
            href=dict(attrs).get('href','')
            if re.fullmatch(r'/move/[a-z0-9-]+',href):
                self.moves.add(norm(href.rsplit('/',1)[1]))
    def handle_endtag(self, tag):
        if tag=='table': self.table_depth=max(0,self.table_depth-1)

def independent_gen(slug, gen):
    url=f'https://pokemondb.net/pokedex/{slug}/moves/{gen}'
    with urlopen(Request(url,headers={'User-Agent':'dexHP-audit/1.0'}),timeout=35) as response:
        parser=DBMoves()
        parser.feed(response.read().decode('utf-8'))
    if not parser.moves: raise ValueError('Nenhuma tabela reconhecida em '+url)
    return parser.moves

def source_rows(data, group):
    rows = set()
    for entry in data['moves']:
        for d in entry['version_group_details']:
            method = METHOD.get(d['move_learn_method']['name'])
            if d['version_group']['name'] == group and method:
                level = d['level_learned_at']
                rows.add(('evolution' if method=='level' and level==0 else method, norm(entry['move']['name']), level if method=='level' and level!=0 else None))
    return rows

def local_rows(moves):
    rows = set()
    for method in ('level','evolution','egg','tutor','tm','tr'):
        for m in moves.get(method, []):
            rows.add(('machine' if method in ('tm','tr') else method, norm(m['name']), int(m['level']) if method=='level' else None))
    return rows

def compare(moves, data, group):
    expected, actual = source_rows(data, group), local_rows(moves)
    return {'expected':len(expected),'actual':len(actual),'missing':sorted(expected-actual), 'extra':sorted(actual-expected)}

def audit(path, ref, cache):
    slug = path.stem
    raw = subprocess.check_output(['git','show',f'{ref}:{path.as_posix()}']) if ref else path.read_bytes()
    d = json.loads(raw)
    species = get_json('https://pokeapi.co/api/v2/pokemon-species/'+slug+'/')
    varieties = [v['pokemon']['name'] for v in species['varieties']]
    default = next(v['pokemon']['name'] for v in species['varieties'] if v['is_default'])
    def variant(name):
        n = name.lower()
        if 'alola' in n:
            suffix = '-totem-alola' if 'dominante' in n else '-alola'
            return slug+suffix if slug+suffix in varieties else None
        return None
    results = []
    independent = {}
    roman = dict(zip(('I','II','III','IV','V','VI','VII','VIII','IX'),range(1,10)))
    for key, record in d['records'].items():
        group = EDITION.get(key)
        units = [(default, record['moves_by_method'])]
        units += [(variant(f['name']),f['moves_by_method']) for f in record.get('forms',[]) if 'moves_by_method' in f]
        for form,moves in units:
            row = {'edition':key,'form':form,'version_group':group,
                   'special_method_count':len(moves.get('other',[]))}
            if not group or not form:
                row['status']='unmapped'
            else:
                if form not in cache: cache[form] = get_json('https://pokeapi.co/api/v2/pokemon/'+form+'/')
                row.update(compare(moves,cache[form],group))
                row['status']='source_empty' if not row['expected'] else ('difference' if row['missing'] or row['extra'] else 'match')
            gen=roman.get(record.get('gen'))
            if gen:
                if gen not in independent:
                    try: independent[gen]=independent_gen(slug,gen)
                    except Exception as e: independent[gen]=str(e)
                db=independent[gen]
                row['independent_generation_only'] = {'source':f'https://pokemondb.net/pokedex/{slug}/moves/{gen}', 'status':'source_error','error':db} if isinstance(db,str) else {'source':f'https://pokemondb.net/pokedex/{slug}/moves/{gen}','status':'candidate_review','not_seen':sorted({name for _,name,_ in local_rows(moves)}-db)}
            results.append(row)
    return {'species':slug,'source':'https://pokeapi.co/api/v2/','source_is_independent':False,
            'records':results,'editorial_status':'not_certified',
            'footprint':d.get('morphology',{}).get('footprint'),
            'pending':d.get('audit',{}).get('pending_verification',[]),
            'media_counts':{k:len(v) for k,v in d.get('media_appearances',{}).items() if isinstance(v,list)}}

class TestAudit(unittest.TestCase):
    def test_db(self):
        p=DBMoves()
        p.feed('<a href="/move/tackle">outside</a><table><tr><td><a href="/move/quick-attack">Quick Attack</a></td></tr></table>')
        self.assertEqual(p.moves,{'quickattack'})
    def test_mapping(self):
        self.assertEqual(EDITION['red-jp'],'red-green-japan')
        self.assertEqual(EDITION['brilliant-diamond'],'brilliant-diamond-shining-pearl')
    def test_compare(self):
        src={'moves':[{'move':{'name':'quick-attack'},'version_group_details':[{'version_group':{'name':'red-blue'},'move_learn_method':{'name':'level-up'},'level_learned_at':7}]}]}
        self.assertEqual(compare({'level':[{'name':'Quick Attack','level':7}]},src,'red-blue')['missing'],[])
        self.assertEqual(compare({'level':[{'name':'Quick Attack','level':8}]},src,'red-blue')['missing'],[('level','quickattack',7)])
        self.assertEqual(compare({'tm':[{'name':'Toxic'}]},src,'red-blue')['extra'],[('machine','toxic',None)])
        self.assertEqual(compare({},src,'yellow')['expected'],0)

def prepare_footprint(slug, ref, out):
    path=Path('pokemon')/(slug+'.json')
    raw=subprocess.check_output(['git','show',f'{ref}:{path.as_posix()}']) if ref else path.read_bytes()
    d=json.loads(raw)
    fp=d['morphology']['footprint']
    if fp.get('status')=='absent': return {'status':'documented_absent'}
    canonical='https://github.com/pret/pokeemerald/blob/master/graphics/pokemon/'+slug+'/footprint.png'
    if fp.get('source')!=canonical:
        return {'status':'source_review_required','source':fp.get('source')}
    target=out/path
    target.parent.mkdir(parents=True,exist_ok=True)
    target.write_bytes(raw)
    (out/'scripts').mkdir(exist_ok=True)
    shutil.copyfile('scripts/footprints.cjs',out/'scripts/footprints.cjs')
    url='https://raw.githubusercontent.com/pret/pokeemerald/master/graphics/pokemon/'+slug+'/footprint.png'
    subprocess.run(['node',str(out/'scripts/footprints.cjs'),'--prepare',slug,'--url',url,'--source',canonical,'--white-background'],check=True)
    d=json.loads(target.read_text())
    d['morphology']['footprint']['description']='Pegada histórica de Pokémon Emerald, preparada em PNG transparente. Amostra de produção; publicação depende de integração autorizada.'
    target.write_text(json.dumps(d,ensure_ascii=False,indent=2)+'\\n',encoding='utf-8')
    return {'status':'prepared','path':'pokemon/media/footprints/F'+d['number']+'.png'}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('species',nargs='*')
    p.add_argument('--ref',default=None,help='Git ref contendo as fichas a auditar')
    p.add_argument('--output',default='dex-production-report.json')
    p.add_argument('--prepare-dir',type=Path,help='Grava candidatos com pegadas em diretório separado, sem publicar')
    p.add_argument('--self-test',action='store_true')
    a=p.parse_args()
    if a.self_test:
        return 0 if unittest.TextTestRunner().run(unittest.defaultTestLoader.loadTestsFromTestCase(TestAudit)).wasSuccessful() else 1
    if not a.species or len(a.species)>20 or any(not re.fullmatch(r'[a-z0-9-]+',s) for s in a.species):
        p.error('informe de 1 a 20 slugs válidos')
    report={'schema':1,'certified':False,'items':[],'errors':[]}
    cache={}
    for s in a.species:
        try:
            item=audit(Path('pokemon')/(s+'.json'),a.ref,cache)
            report['items'].append(item)
            if a.prepare_dir:
                try: item['footprint_preparation']=prepare_footprint(s,a.ref,a.prepare_dir.resolve())
                except Exception as e: item['footprint_preparation']={'status':'error','error':str(e)}
        
        except Exception as e: report['errors'].append({'species':s,'error':str(e)})
    Path(a.output).write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    for item in report['items']:
        counts=defaultdict(int)
        for row in item['records']: counts[row['status']]+=1
        print(item['species'],dict(counts),item.get('footprint_preparation',{}))
        for row in item['records']:
            if row['status']!='match':
                print('REVISAR',item['species'],row['edition'],row['form'],row['status'], 'missing:',row.get('missing',[]),'extra:',row.get('extra',[]))
        print('Triagem externa:',sum(r.get('independent_generation_only',{}).get('status')=='source_error' for r in item['records']),'registros com fonte indisponível')
    print('Erros de coleta:',len(report['errors']))
    return 1 if report['errors'] else 0
if __name__=='__main__': sys.exit(main())
