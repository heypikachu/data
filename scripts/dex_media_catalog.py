"""Reusable source-backed title/release metadata (not species appearance evidence)."""
FILM_SOURCE='https://bulbapedia.bulbagarden.net/wiki/Pokemon_movies'
BR_SOURCE='https://bulbapedia.bulbagarden.net/wiki/Brazil'
GAME_SOURCE='https://press.pokemon.com/en/Items/Schedule?period=All&types=1'
GAME_RELEASES='https://bulbapedia.bulbagarden.net/wiki/List_of_games_by_release_date'
# Movie 14 has two cuts; do not infer which from an ambiguous P14 row.
FILMS={
1:(1998,'Mewtwo Strikes Back','Mewtwo Contra-Ataca','ミュウツーの逆襲'),
2:(1999,'The Power of One','O Poder de Um','幻のポケモン ルギア爆誕'),
3:(2000,'Spell of the Unown: Entei','O Feitiço dos Unown','結晶塔の帝王 ENTEI'),
4:(2001,'Celebi: The Voice of the Forest','Viajantes do Tempo — Celebi, a Voz da Floresta','セレビィ時を超えた遭遇'),
5:(2002,'Pokémon Heroes: Latios & Latias','Heróis Pokémon','水の都の護神 ラティアスとラティオス'),
6:(2003,'Jirachi: Wish Maker','Jirachi — Realizador de Desejos','七夜の願い星 ジラーチ'),
7:(2004,'Destiny Deoxys','Alma Gêmea','裂空の訪問者 デオキシス'),
8:(2005,'Lucario and the Mystery of Mew','Lucario e o Mistério de Mew','ミュウと波導の勇者 ルカリオ'),
9:(2006,'Pokémon Ranger and the Temple of the Sea','Pokémon Ranger e o Lendário Templo do Mar','ポケモンレンジャーと蒼海の王子 マナフィ'),
10:(2007,'The Rise of Darkrai','O Pesadelo de Darkrai','ディアルガVSパルキアVSダークライ'),
11:(2008,'Giratina and the Sky Warrior','Giratina e o Cavaleiro do Céu','ギラティナと氷空の花束 シェイミ'),
12:(2009,'Arceus and the Jewel of Life','Arceus e a Joia da Vida','アルセウス 超克の時空へ'),
13:(2010,'Zoroark: Master of Illusions','Zoroark — Mestre das Ilusões','幻影の覇者ゾロアーク'),
15:(2012,'Kyurem VS. The Sword of Justice','Kyurem contra a Espada da Justiça','キュレムVS聖剣士ケルディオ'),
16:(2013,'Genesect and the Legend Awakened','Genesect e a Lenda Revelada','神速のゲノセクト ミュウツー覚醒'),
17:(2014,'Diancie and the Cocoon of Destruction','Diancie e o Casulo da Destruição','破壊の繭とディアンシー'),
18:(2015,'Hoopa and the Clash of Ages','Hoopa e o Duelo Lendário','光輪の超魔神 フーパ'),
19:(2016,'Volcanion and the Mechanical Marvel','Volcanion e a Maravilha Mecânica','ボルケニオンと機巧のマギアナ'),
20:(2017,'I Choose You!','Eu escolho você!','キミにきめた！'),
21:(2018,'The Power of Us','O poder de todos','みんなの物語'),
22:(2019,'Mewtwo Strikes Back—Evolution','Mewtwo contra-ataca — Evolução','ミュウツーの逆襲 EVOLUTION'),
23:(2020,'Secrets of the Jungle','Segredos da selva','ココ')}
SPIN={
'quest':('Pokémon Quest',2018,'RPG',GAME_SOURCE),
'pokémon quest':('Pokémon Quest',2018,'RPG',GAME_SOURCE),
'smile':('Pokémon Smile',2020,'Mobile',GAME_SOURCE),
'sleep':('Pokémon Sleep',2023,'Mobile',GAME_SOURCE),
'go':('Pokémon GO',2016,'Mobile',GAME_SOURCE),
'pokémon go':('Pokémon GO',2016,'Mobile',GAME_SOURCE),
'new snap':('New Pokémon Snap',2021,'Fotografia',GAME_RELEASES),
'snap':('Pokémon Snap',1999,'Fotografia',GAME_RELEASES),
'pinball':('Pokémon Pinball',1999,'Pinball',GAME_RELEASES),
'pinball: rubí y zafiro':('Pokémon Pinball: Ruby & Sapphire',2003,'Pinball',GAME_RELEASES),
'pokémon rumble rush':('Pokémon Rumble Rush',2019,'Ação',GAME_SOURCE),
'masters ex':('Pokémon Masters EX',2019,'Mobile',GAME_SOURCE),
'pokémon masters ex':('Pokémon Masters EX',2019,'Mobile',GAME_SOURCE)}
