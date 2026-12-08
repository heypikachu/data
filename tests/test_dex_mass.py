import sys,unittest,tempfile,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import dex_mass as m
import dex_editorial as e
class Mass(unittest.TestCase):
    def test_100(self):
        a=m.plan(18,117);self.assertEqual(len(a),5);self.assertEqual([x['start'] for x in a],[18,38,58,78,98]);self.assertEqual(a[-1]['end'],117)
    def test_bounds(self):
        for a,b in [(0,1),(18,118),(22,18)]:
            with self.assertRaises(ValueError):m.plan(a,b)
    def test_missing(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t);(p/'batch-report.json').write_text(json.dumps({'items':[{'number':18,'state':'existing_reused','editorial_ready':False}]}));d=m.collect(p,18,19);self.assertEqual(d['states'],{'existing_reused':1,'missing':1});self.assertFalse(d['all_ready'])
    def test_locations(self):
        doc=e.parse_html('<h2>Where to find Pidgeot</h2><table><tr><th><span class="igame red">Red</span><br><span class="igame blue">Blue</span></th><td>Evolve Pidgeotto</td></tr><tr><th>Ruby<br>Sapphire</th><td>Trade/migrate from another game</td></tr><tr><th>Black 2<br>White 2</th><td>Trade</td></tr></table>')
        loc=e.location_rows(doc);self.assertEqual(loc['rb'],'Evolve Pidgeotto');self.assertEqual(loc['ruby'],loc['sapphire']);self.assertEqual(loc['black2'],'Trade');self.assertEqual(e.location_pt(loc['ruby'])[0],'available')
    def test_media(self):
        doc=e.parse_html('<h2>In animation</h2><h3>Main series</h3><p><a href="/wiki/EP081">Pallet Party Panic</a></p><h2>In the manga</h2><p><a href="/wiki/PS018">A Tale of Ninetales</a></p>')
        a=e.identifiers(doc,'https://bulbapedia.bulbagarden.net/wiki/Test');self.assertEqual(a['anime'][0]['code'],'EP081');self.assertEqual(a['manga'][0]['code'],'PS018')
    def test_wikidex(self):
        doc=e.parse_html('<h3>En el anime[editar código]</h3><table><tr><td>EP079 (ES)</td><td>Contexto</td></tr></table><h3>En las películas</h3><table><tr><td><a href="/wiki/P20">P20</a></td><td>Contexto</td></tr></table>')
        a=e.wikidex_media(doc,'https://www.wikidex.net/wiki/Pidgeot');self.assertEqual(a['anime'][0]['namespace'],'wikidex');self.assertEqual(a['films'][0]['code'],'P20')
    def test_no_false_approval(self):
        report={'candidate_sha256':'test','source_match_count':1,'source_row_count':1,'pending':[],'editorial':{}}
        q={'blocking':0,'warnings':43}
        self.assertFalse(e.approval({},q,report,None)['ready'])
        r={'sha256':'test','checks':{k:{'status':'verified','evidence':['source']} for k in e.CHECKLIST}}
        self.assertTrue(e.approval({},q,report,r)['ready'])
        report['pending']=['unknown'];self.assertFalse(e.approval({},q,report,r)['ready'])
if __name__=='__main__':unittest.main()
