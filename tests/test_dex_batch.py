import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import dex_batch as b

class BatchTests(unittest.TestCase):
    def test_past_ability_slots(self):
        def a(slot,name):
            return {'slot':slot,'ability':{'name':name} if name else None,'is_hidden':slot==3}
        p={'abilities':[a(1,'intimidate'),a(2,'shed-skin'),a(3,'unnerve')],
           'past_abilities':[{'generation':{'url':'/4/'},'abilities':[a(3,None)]}]}
        self.assertEqual([x['ability']['name'] for x in b.abilities_for(p,4)],['intimidate','shed-skin'])
        self.assertEqual(len(b.abilities_for(p,5)),3)
        self.assertEqual(b.abilities_for(p,1),[])
    def test_edition_map(self):
        self.assertEqual(b.EDITION['red-jp'],'red-green-japan')
        self.assertEqual(b.EDITION['legends-za'],'legends-za')
    def test_stat_history(self):
        def s(name,value):return {'stat':{'name':name},'base_stat':value,'effort':0}
        p={'stats':[s('hp',35),s('attack',60),s('defense',44),s('special-attack',40),s('special-defense',54),s('speed',55)],'past_stats':[{'generation':{'url':'/1/'},'stats':[s('special',40)]}]}
        self.assertEqual(b.stats_for(p,1)[0],[35,60,44,40,55])
        self.assertEqual(b.stats_for(p,9)[0],[35,60,44,40,54,55])
    def test_no_invented_sprite(self):
        self.assertIsNone(b.sprite_for({'sprites':{}},'scarlet-violet',9)['sprite'])
    def test_no_invented_translation(self):
        self.assertIsNone(b.flavor({'flavor_text_entries':[{'version':{'name':'red'},'language':{'name':'en'},'flavor_text':'test'}]},'rb','red-blue'))
