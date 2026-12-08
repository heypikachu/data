import sys,unittest,tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import dex_fill as f
import dex_editorial as e
class Fill(unittest.TestCase):
    def test_japanese(self):
        x={'red':{'en':'English Blue','ja-hrkt':'日本赤'},'blue':{'en':'English Blue','ja-hrkt':'日本青'}}
        self.assertEqual(f.entry_src(x,'red-jp')[:2],('日本赤','ja'))
        self.assertEqual(f.entry_src(x,'green-jp')[:2],('日本赤','ja'))
        self.assertEqual(f.entry_src(x,'rb')[:2],('English Blue','en'))
        self.assertIsNone(f.entry_src(x,'gold'))
    def test_missing_translation(self):
        with tempfile.TemporaryDirectory() as t:
            z=f.Translator(t,False)
            self.assertEqual(z.translate('test','en'),(None,None))
            self.assertEqual(z.translate('Português','pt-br'),('Português','source_portuguese'))
    def test_media_rows(self):
        doc=e.parse_html('<h3>En las películas</h3><table><tr><td>P20</td><td>Participa en una batalla.</td></tr></table><h3>Otros videojuegos</h3><table><tr><td></td><td>Quest</td><td>Montaña</td></tr><tr><td></td><td>Sleep</td><td>No aparece en el juego.</td></tr></table>')
        rows,spins=f.media_rows(doc,'https://www.wikidex.net/wiki/Pidgeot')
        self.assertEqual(rows[0]['codes'],['P20']);self.assertEqual(rows[0]['context_es'],'Participa en una batalla.')
        self.assertEqual(len(spins),1);self.assertEqual(spins[0]['game_source_label'],'Quest')
    def test_no_fake_movie(self):
        self.assertNotIn(14,f.mc.FILMS)
if __name__=='__main__':unittest.main()
