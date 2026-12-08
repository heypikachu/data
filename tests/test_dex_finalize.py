import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import dex_finalize as f
class Finalize(unittest.TestCase):
    def test_absence_only_if_proven(self):
        d={'records':{'sun':{'pokedex_entry':'copied','pokedex_number':'Nacional #0018'},'ultra-sun':{'pokedex_entry':'original'}}}
        sp={'id':18,'pokedex_numbers':[{'pokedex':{'name':'national'},'entry_number':18},{'pokedex':{'name':'updated-alola'},'entry_number':99}]}
        change=f.fix(d,sp,{})
        self.assertEqual(len(change),2)
        self.assertEqual(d['records']['ultra-sun']['pokedex_entry'],'original')
        self.assertIn('Não possui',d['records']['sun']['pokedex_entry'])
        self.assertEqual(f.fix(d,sp,{}),[])
    def test_za_number(self):
        sp={'id':18,'pokedex_numbers':[{'pokedex':{'name':'lumiose-city'},'entry_number':23},{'pokedex':{'name':'hyperspace'},'entry_number':45}]}
        d={'records':{'za':{'pokedex_number':'Nacional #0018'}}}
        self.assertEqual(len(f.fix(d,sp,{})),1)
        self.assertEqual(d['records']['za']['pokedex_number'],'Lumiose #023 / Hyperspace Lumiose #045')
if __name__=='__main__':unittest.main()
