'use strict';
const assert = require('node:assert/strict');
const { test } = require('node:test');
const vm = require('node:vm');
const fs = require('node:fs');
const path = require('node:path');
const loaderSource = fs.readFileSync(path.join(__dirname, '..', 'hp-dex', 'hp-dex-loader.js'), 'utf8');
const ENGINE = fs.readFileSync(path.join(__dirname, '..', 'hp-dex', 'hp-dex.js'), 'utf8');
const RELEASE = 'fb50db1382d9575c2b6cf70a1e0163d1c72cc6eb';

async function runLoader(manifest, legacy = false) {
  const nodes = [];
  const app = {dataset: {},querySelector(){return null;},appendChild(){}};
  const scripts = legacy ? [{
    src:'https://cdn.jsdelivr.net/gh/heypikachu/data@main/hp-dex/hp-dex.js',
    hasAttribute(){return false;}
  }] : [];
  const doc = {
    readyState: 'complete', scripts,
    querySelectorAll(selector){return selector.includes('hp-dex-app')?[app]:[];},
    createElement(kind){return {tagName:kind,attrs:{},setAttribute(k,v){this.attrs[k]=v;},remove(){},hasAttribute(k){return k in this.attrs;}};},
    head:{appendChild(el){nodes.push(el);queueMicrotask(()=>el.onload&&el.onload());}}
  };
  const win = {fetch:async()=>({ok:true,json:async()=>manifest}),setTimeout,clearTimeout,dispatchEvent(){}};
  const context = {window:win,document:doc,console:{error(){},warn(){}},Date,
    CustomEvent:class{constructor(){}},AbortController,Promise};
  vm.runInNewContext(loaderSource,context);
  await new Promise(resolve=>setTimeout(resolve,20));
  return {nodes,app,win,context};
}
test('a release carrega CSS e JS do mesmo commit imutável',async()=>{
  const state=await runLoader({schema:1,release:'1',commit:RELEASE,previous:null});
  assert.equal(state.nodes.length,2);
  assert.match(state.nodes[0].href,new RegExp('@'+RELEASE+'/hp-dex/hp-dex.css'));
  assert.match(state.nodes[1].src,new RegExp('@'+RELEASE+'/hp-dex/hp-dex.js'));
  assert.equal(state.app.dataset.hpDexRuntimeCommit,RELEASE);
});
test('não mistura carregador novo com script legado',async()=>{
  const state=await runLoader({schema:1,commit:RELEASE},true);
  assert.equal(state.nodes.length,0);
});
test('não inicializa carregador duplicado',async()=>{
  const state=await runLoader({schema:1,commit:RELEASE});
  vm.runInNewContext(loaderSource,state.context);
  await new Promise(resolve=>setTimeout(resolve,10));
  assert.equal(state.nodes.length,2);
});
test('motor contém a soma de EVs, e não usa maior valor',()=>{
  assert.match(ENGINE,/const totalEv\s*=\s*rec\.ev_yield\.reduce/);
  assert.doesNotMatch(ENGINE,/const maxEv\s*=\s*Math\.max\(\.\.\.rec\.ev_yield\)/);
  assert.match(ENGINE,/Distribuição de EVs/);
  const c=JSON.parse(fs.readFileSync(path.join(__dirname,'..','pokemon','charmeleon.json'),'utf8'));
  assert.deepEqual(c.records.za.ev_yield,[0,0,0,1,0,1]);
  assert.equal(c.records.za.ev_yield.reduce((a,b)=>a+b,0),2);
});

test('registro de navegação consulta sem cache, recupera falhas e preserva links publicados', async()=>{
  const start = ENGINE.indexOf('  // Registro central:');
  const end = ENGINE.indexOf('  const DEX_HOME_SPRITES',start);
  assert.ok(start >= 0 && end > start);
  const registrySource = ENGINE.slice(start,end);
  const calls = [];
  let queue = [
    {ok:false,status:503},
    {ok:true,json:async()=>({schema:1,pokemon:{12:{name:'Butterfree',published:true,url:'https://dex.heypikachu.com/butterfree'},13:{name:'Weedle',published:true,url:'https://dex.heypikachu.com/weedle'}}})}
  ];
  const ctx = {fetch:async(url,options)=>{calls.push({url,options});return queue.shift();},
    Date, AbortController, setTimeout, clearTimeout, console:{warn(){}}};
  const state = await vm.runInNewContext('(async()=>{'+registrySource+'return {links:DEX_PUBLISHED,refresh:carregarRegistroDex};})()',ctx);
  assert.equal(state.links[13],'https://dex.heypikachu.com/weedle');
  assert.equal(calls.length,2);
  assert.equal(calls[0].options.cache,'no-store');
  assert.match(calls[0].url,/\?v=\d+$/);
  queue = [{ok:true,json:async()=>({schema:1,pokemon:{12:{name:'Butterfree',published:true,url:'https://dex.heypikachu.com/butterfree'}}})}];
  await state.refresh();
  assert.equal(state.links[13],'https://dex.heypikachu.com/weedle');
  queue = [{ok:true,json:async()=>({schema:1,pokemon:{14:{name:'Kakuna',published:true,url:'https://dex.heypikachu.com/kakuna'},15:{name:'Beedrill',published:false,url:'https://dex.heypikachu.com/beedrill'}}})}];
  assert.equal(await state.refresh(),true);
  assert.equal(state.links[14],'https://dex.heypikachu.com/kakuna');
  assert.equal(state.links[15],undefined);
  assert.match(ENGINE,/event\.persisted\) revalidarLinksDex\(true\)/);
  assert.match(ENGINE,/visibilitychange/);
});

test('registro válido porém antigo não bloqueia o próximo Pokémon publicado', async()=>{
  const start = ENGINE.indexOf('  // Registro central:');
  const end = ENGINE.indexOf('  const DEX_HOME_SPRITES',start);
  const registrySource = ENGINE.slice(start,end);
  const entry = (name,slug)=>({name,published:true,url:'https://dex.heypikachu.com/'+slug});
  const old = {schema:1,pokemon:{12:entry('Butterfree','butterfree'),13:entry('Weedle','weedle')}};
  const fresh = {schema:1,pokemon:{...old.pokemon,14:entry('Kakuna','2026/11/kakuna.html'),15:entry('Beedrill','2026/11/beedrill.html')}};
  const calls = [];
  const ctx = {fetch:async(url,options)=>{
    calls.push({url,options});
    return {ok:true,json:async()=>url.includes('api.github.com')?fresh:old};
  },Date,AbortController,setTimeout,clearTimeout,console:{warn(){}}};
  const state = await vm.runInNewContext('(async()=>{'+registrySource+'return {links:DEX_PUBLISHED,refresh:carregarRegistroDex};})()',ctx);
  assert.equal(state.links[14],undefined);
  assert.equal(await state.refresh(13),true);
  assert.equal(state.links[14],fresh.pokemon[14].url);
  assert.equal(state.links[15],fresh.pokemon[15].url);
  assert.equal(calls.find(c=>c.url.includes('api.github.com')).options.headers.Accept,'application/vnd.github.raw+json');
  assert.match(ENGINE,/revalidarLinksDex\(true\)/);
});

test('hero retro: escala inteira e limitada somente para pixel art de gerações I–V',()=>{
  const start = ENGINE.indexOf('  function escalaSpriteRetro(');
  const end = ENGINE.indexOf('  function atualizarImagem(',start);
  assert.ok(start >= 0 && end > start);
  const ctx = vm.runInNewContext('(()=>{'+ENGINE.slice(start,end)+'return {escalaSpriteRetro,dimensionarSpriteRetro,enquadrarSpriteRetro};})()');
  const retro = 'https://raw.githubusercontent.com/PokeAPI/sprites/master/sprites/pokemon/versions/generation-i/yellow/transparent/16.png';
  const emerald = retro.replace('generation-i/yellow/transparent','generation-iii/emerald');
  const gif = retro.replace('generation-i/yellow/transparent/16.png','generation-v/black-white/animated/16.gif');
  const modern = retro.replace('generation-i/yellow/transparent/16.png','generation-ix/legends-za/16.webp');
  const home = 'https://cdn.jsdelivr.net/gh/PokeAPI/sprites@master/sprites/pokemon/other/home/16.png';
  assert.equal(ctx.escalaSpriteRetro(retro,56,56),280);
  assert.equal(ctx.escalaSpriteRetro(emerald,64,64),320);
  assert.equal(ctx.escalaSpriteRetro(gif,40,60),200);
  assert.equal(ctx.escalaSpriteRetro(modern,64,64),0);
  assert.equal(ctx.escalaSpriteRetro(home,64,64),0);
  assert.equal(ctx.escalaSpriteRetro(retro,256,256),0);
  assert.equal(ctx.escalaSpriteRetro(retro,0,0),0);
  // Pidgey de Pearl: imagem 80×80, área visível de 34×35.
  const pixels = new Uint8ClampedArray(80 * 80 * 4);
  for (let y = 21; y <= 55; y++) {
    for (let x = 24; x <= 57; x++) pixels[(y * 80 + x) * 4 + 3] = 255;
  }
  assert.equal(ctx.enquadrarSpriteRetro(pixels,80,80),
    `scale(${1.125 / (35 / 80)}) translate(-1.25%, 1.875%)`);
  assert.equal(ctx.enquadrarSpriteRetro(pixels,80,80,0.93),
    `scale(${0.93 / (35 / 80)}) translate(-1.25%, 1.875%)`);
  assert.equal(ctx.enquadrarSpriteRetro(new Uint8ClampedArray(16).fill(255),2,2,0.93),'scale(1) translate(0%, 0%)');
  assert.equal(ctx.enquadrarSpriteRetro(new Uint8ClampedArray(16),2,2),'');
  assert.equal(ctx.enquadrarSpriteRetro(new Uint8ClampedArray(16).fill(255),2,2),'scale(1.125) translate(0%, 0%)');
  const classes = new Set(), styles = new Map();
  const img = {naturalWidth:56,naturalHeight:56,
    classList:{add:k=>classes.add(k),remove:k=>classes.delete(k)},
    style:{setProperty:(k,v)=>styles.set(k,v),removeProperty:k=>styles.delete(k)}};
  ctx.dimensionarSpriteRetro(img,retro);
  assert.equal(classes.has('hp-hero-retro'),true);
  assert.equal(styles.get('--hp-retro-width'),'280px');
  styles.set('--hp-retro-transform','scale(2)');
  ctx.dimensionarSpriteRetro(img,modern);
  assert.equal(classes.has('hp-hero-retro'),false);
  assert.equal(styles.has('--hp-retro-width'),false);
  assert.equal(styles.has('--hp-retro-transform'),false);
  const css = fs.readFileSync(path.join(__dirname,'..','hp-dex','hp-dex.css'),'utf8');
  assert.match(css,/#hp-dex-app #charart\.hp-hero-retro\s*\{[^}]*image-rendering:\s*pixelated/);
  assert.match(ENGINE,/img\.onload = \(\) => \{\s*dimensionarSpriteRetro\(img, url\)/);
});

test('hero resolve sprite por edição nas fichas HOME e preserva formas e imagens cadastradas',()=>{
  const map = ENGINE.slice(ENGINE.indexOf('  const SPRITE_POR_EDICAO ='), ENGINE.indexOf('  // Seleção persistente'));
  const resolver = ENGINE.slice(ENGINE.indexOf('  function candidatosSpriteDaEdicao('), ENGINE.indexOf('  //  ATUALIZA O SPRITE DO HERÓI'));
  const ctx = vm.runInNewContext(`(()=>{
    const POKEDEX_DATA = {number:'0001'}, SPRITE_BASE_URL = null;
    let CURRENT_GAME, pokemonId = 'bulbasaur';
    ${map}
    ${resolver}
    return (jogo, rec, opcoes) => {
      CURRENT_GAME = jogo;
      return gerarCandidatosSprite(rec, opcoes);
    };
  })()`);
  const home = 'https://raw.githubusercontent.com/PokeAPI/sprites/master/sprites/pokemon/other/home/1.png';
  const rec = {sprite:home,sprite_shiny:home.replace('/1.png','/shiny/1.png')};
  const escolher = (jogo, opcoes) => Array.from(ctx(jogo,rec,opcoes));
  assert.match(escolher('yellow')[0],/generation-i\/yellow\/transparent\/1\.png$/);
  assert.match(escolher('pearl',{shiny:true})[0],/generation-iv\/diamond-pearl\/shiny\/1\.png$/);
  assert.match(escolher('x')[0],/generation-vi\/x-y\/1\.png$/);
  assert.match(escolher('sun')[0],/generation-vii\/ultra-sun-ultra-moon\/1\.gif$/);
  assert.match(escolher('scarlet')[0],/generation-ix\/scarlet-violet\/1\.webp$/);
  assert.equal(escolher('unknown')[0],home);
  const forma = home.replace('/1.png','/10001.png');
  assert.deepEqual(escolher('x',{formSprite:forma}),[forma]);
  const curado = 'https://example.org/bulbasaur.gif';
  assert.equal(ctx('sun',{sprite:curado})[0],curado);
});

test('ficha legada troca a folha em cache só depois de carregar o CSS publicado', async ()=>{
  const start = ENGINE.indexOf('  async function carregarEstiloLegado(');
  const end = ENGINE.indexOf('  const template = ',start);
  const prefixo = 'https://cdn.jsdelivr.net/gh/heypikachu/data@';
  const commit = 'a'.repeat(40);
  let anexo;
  let removeuAntigo = false;
  let removeuNovo = false;
  const antigo = {
    href: prefixo+'main/hp-dex/hp-dex.css',
    after: elemento => { anexo = elemento; },
    remove: () => { removeuAntigo = true; }
  };
  const documento = {
    querySelector: () => antigo,
    createElement: () => ({ remove: () => { removeuNovo = true; } })
  };
  const buscar = async () => ({ok:true,json:async()=>({schema:1,commit})});
  const executar = vm.runInNewContext(`(async (script,document,fetch)=>{
    ${ENGINE.slice(start,end)}
    await carregarEstiloLegado();
  })`);
  await executar({src:prefixo+commit+'/hp-dex/hp-dex.js'},documento,buscar);
  assert.equal(anexo,undefined);
  await executar({src:prefixo+'main/hp-dex/hp-dex.js'},documento,buscar);
  assert.equal(anexo.href,prefixo+commit+'/hp-dex/hp-dex.css');
  assert.equal(removeuAntigo,false);
  anexo.onerror();
  assert.equal(removeuNovo,true);
  assert.equal(removeuAntigo,false);
  anexo.onload();
  assert.equal(removeuAntigo,true);
});

test('Onde obter agrupa locais de Legends Z-A e preserva observações distintas',()=>{
  const inicio = ENGINE.indexOf('  function organizarObtencaoRapida(');
  const fim = ENGINE.indexOf('  function preencherRespostasRapidas(',inicio);
  assert.ok(inicio >= 0 && fim > inicio);
  const organizar = vm.runInNewContext('(()=>{const escapeHtml=s=>String(s).replace(/&/g,"&amp;").replace(/</g,"&lt;");'+ENGINE.slice(inicio,fim)+'return organizarObtencaoRapida;})()');
  const ler = nome => JSON.parse(fs.readFileSync(path.join(__dirname,'..','pokemon',nome+'.json'),'utf8')).records;
  const pidgey = ler('pidgey');
  const za = organizar(pidgey.za);
  for (const local of ['Wild Zone 1','Wild Zone 5','Bleu District','Jaune District','Magenta District','Rouge District','Vert District','Hyperspace Lumiose']) assert.ok(za.includes(local),local);
  assert.equal(za.split('Localização geral confirmada; setores e níveis a conferir.').length-1,1);
  assert.ok(za.includes('Distorções Normal 1–3 estrelas e Flying 1 ou 3 estrelas.'));
  assert.equal(za.split('class="hp-quick-obtain-group"').length-1,2);
  const beedrill = ler('beedrill');
  const silver = organizar(beedrill.silver);
  assert.ok(silver.includes('Evolução de Kakuna no nível 10.'));
  assert.ok(silver.includes('Ilex Forest'));
  const charizard = ler('charizard');
  assert.ok(organizar(charizard.za).includes(charizard.za.obtaining));
  assert.ok(organizar({}).includes('Obtenção não registrada nesta edição.'));
  assert.ok(organizar({obtaining:'<script>'}).includes('&lt;script>'));
  const dados = {obtaining:'A: Igual. B: Igual. C: Distinto. Observação extra.',encounters:[{location:'A',details:'Igual.'},{location:'B',details:'Igual.'},{location:'C',details:'Distinto.'}]};
  const agrupado = organizar(dados);
  assert.ok(agrupado.includes('A · B'));
  assert.ok(agrupado.includes('Distinto.'));
  assert.ok(agrupado.includes('Observação extra.'));
});

test('notas públicas de movimentos preservam informação editorial e não exibem metadados incidentais',()=>{
  const inicio = ENGINE.indexOf('  function notaPublicaMovimentos(');
  const fim = ENGINE.indexOf('  function organizarObtencaoRapida(',inicio);
  assert.ok(inicio >= 0 && fim > inicio);
  const formatar = vm.runInNewContext('(()=>{'+ENGINE.slice(inicio,fim)+'return notaPublicaMovimentos;})()');
  const pidgey = JSON.parse(fs.readFileSync(path.join(__dirname,'..','pokemon','pidgey.json'),'utf8')).records;
  assert.match(formatar(pidgey.za),/níveis Plus, potência, tempo de recarga, máquinas técnicas e golpes de Pokémon Alfa/);
  assert.match(formatar(pidgey.rb),/Transferências entre gerações e eventos ainda requerem conferência independente/);
  assert.doesNotMatch(pidgey.za.learnset_notes,/PokeAPI|Serebii/);
  const arquivoPidgey = JSON.parse(fs.readFileSync(path.join(__dirname,'..','pokemon','pidgey.json'),'utf8'));
  assert.match(arquivoPidgey.audit.editorial_note_archive.za,/PokeAPI/);
  assert.match(formatar({learnset_notes:arquivoPidgey.audit.editorial_note_archive.za}),/níveis Plus/);
  for (const nome of ['bulbasaur','ivysaur','venusaur','charmander','charmeleon','charizard','squirtle','wartortle','blastoise','caterpie','metapod','butterfree','weedle','kakuna','beedrill','pidgey','pidgeotto','pidgeot']) {
    const dados = JSON.parse(fs.readFileSync(path.join(__dirname,'..','pokemon',nome+'.json'),'utf8'));
    for (const [jogo,rec] of Object.entries(dados.records)) {
      assert.doesNotMatch(formatar(rec), /PokeAPI|Serebii|Bulbapedia|pokemondb\.net|Pokémon Database|machines\.csv|move_changelog\.csv/i, nome+' '+jogo);
    }
  }
  assert.equal(formatar({learnset_notes:'Crédito obrigatório: autor da imagem.'}),'Crédito obrigatório: autor da imagem.');
  assert.match(formatar({}),/auditoria factual em andamento/);
});

test('hero: apenas GIF moderno de Pokémon alado e largo recebe ampliação',()=>{
  const a=ENGINE.indexOf('  function gifModernoAladoLargo(');
  const b=ENGINE.indexOf('  function atualizarImagem(',a);
  assert.ok(a>=0&&b>a);
  const aplicar=vm.runInNewContext('(()=>{'+ENGINE.slice(a,b)+'return gifModernoAladoLargo;})()');
  const base='https://raw.githubusercontent.com/PokeAPI/sprites/master/sprites/pokemon/versions/';
  const gif=base+'generation-vii/ultra-sun-ultra-moon/17.gif';
  const asas={body_shape:{official_category:'Asas',name:'Corpo alado'}};
  const multiplo={body_shape:{official_category:'Múltiplas asas'}};
  assert.equal(aplicar(gif,115,86,asas),true);
  assert.equal(aplicar(gif,124,124,asas),false);
  assert.equal(aplicar(gif,36,49,asas),false);
  assert.equal(aplicar(gif,115,86,{}),false);
  assert.equal(aplicar(gif,115,86,multiplo),true);
  assert.equal(aplicar(gif.replace('generation-vii','generation-v'),115,86,asas),false);
  assert.equal(aplicar(gif.replace('.gif','.png'),115,86,asas),false);
  assert.equal(aplicar(gif.replace('.gif','.webp'),115,86,asas),false);
  assert.equal(aplicar('https://example.com/other/home/17.gif',115,86,asas),false);
  assert.match(ENGINE,/classList\.remove\('hp-hero-3ds', 'hp-hero-modern-motion', 'hp-hero-winged-gif', 'hp-hero-wide-motion'\)/);
  assert.match(ENGINE,/classList\.toggle\('hp-hero-winged-gif', gifModernoAladoLargo/);
});
test('Pidgey e Pidgeotto usam pegadas H!P com transparência RGBA',()=>{
  const zlib=require('node:zlib');
  for(const [species,number,expectedPixels] of [['pidgey','0016',43],['pidgeotto','0017',53]]){
    const j=JSON.parse(fs.readFileSync(path.join(__dirname,'..','pokemon',species+'.json'),'utf8'));
    assert.equal(j.morphology.footprint.icon.url,'https://raw.githubusercontent.com/heypikachu/data/main/pokemon/media/footprints/F'+number+'.png');
    const data=fs.readFileSync(path.join(__dirname,'..','pokemon','media','footprints','F'+number+'.png'));
    assert.equal(data.readUInt32BE(16),16);
    assert.equal(data.readUInt32BE(20),16);
    assert.equal(data[25],6);
    let at=8,parts=[];
    while(at<data.length){const size=data.readUInt32BE(at);if(data.toString('ascii',at+4,at+8)==='IDAT')parts.push(data.subarray(at+8,at+8+size));at+=size+12;}
    const raw=zlib.inflateSync(Buffer.concat(parts));assert.equal(raw.length,16*(1+16*4));
    let prior=Buffer.alloc(64),count=0;
    for(let y=0;y<16;y++){
      const row=Buffer.alloc(64),start=y*65,filter=raw[start];
      for(let x=0;x<64;x++){
        const a=x>=4?row[x-4]:0,b=prior[x],c=x>=4?prior[x-4]:0;
        const p=a+b-c,pa=Math.abs(p-a),pb=Math.abs(p-b),pc=Math.abs(p-c);
        const predictor=[0,a,b,Math.floor((a+b)/2),pa<=pb&&pa<=pc?a:pb<=pc?b:c][filter];
        row[x]=(raw[start+1+x]+predictor)&255;
      }
      for(let x=3;x<64;x+=4)if(row[x]===255)count++;else assert.equal(row[x],0);
      prior=row;
    }
    assert.equal(count,expectedPixels);
  }
});


test('hero: compensação adicional distingue WebP animado de tela quadrada, Pidgey e sprites estáticos',()=>{
  const inicio=ENGINE.indexOf('  function gifModernoAladoLargo(');
  const fim=ENGINE.indexOf('  function atualizarImagem(',inicio);
  assert.ok(inicio>=0&&fim>inicio);
  const helpers=vm.runInNewContext('(()=>{'+ENGINE.slice(inicio,fim)+'return {spriteModernoCandidato,spriteModernoLargoConhecido,proporcaoSilhuetaSprite,analisarSpriteModernoLargo};})()');
  const base='https://raw.githubusercontent.com/PokeAPI/sprites/master/sprites/pokemon/versions/';
  const asas={body_shape:{official_category:'Asas',name:'Corpo alado'}};
  const charizard={body_shape:{name:'Bípede ereto, com asas'}};
  const za=base+'generation-ix/legends-za/';
  for(const id of [17,18]) {
    assert.equal(helpers.spriteModernoLargoConhecido(za+id+'.webp',512,512,asas),true);
    assert.equal(helpers.spriteModernoLargoConhecido(za+'shiny/female/'+id+'.webp',512,512,asas),true);
  }
  assert.equal(helpers.spriteModernoLargoConhecido(za+'6.webp',512,512,charizard),true);
  assert.equal(helpers.spriteModernoCandidato(za+'16.webp',asas),false);
  assert.equal(helpers.spriteModernoCandidato(za+'shiny/16.webp',asas),false);
  assert.equal(helpers.spriteModernoLargoConhecido(za+'16.webp',512,512,asas),false);
  assert.equal(helpers.spriteModernoLargoConhecido(za+'17.png',512,512,asas),false);
  assert.equal(helpers.spriteModernoLargoConhecido(base+'generation-v/black-white/animated/17.gif',115,86,asas),false);
  assert.equal(helpers.spriteModernoLargoConhecido(base+'generation-vii/ultra-sun-ultra-moon/17.gif',115,86,asas),true);
  assert.equal(helpers.spriteModernoLargoConhecido(base+'generation-vii/ultra-sun-ultra-moon/16.gif',115,86,asas),false);
  assert.equal(helpers.spriteModernoLargoConhecido(base+'generation-viii/brilliant-diamond-shining-pearl/17.webp',512,512,asas),false);
  const pixels=new Uint8ClampedArray(128*128*4);
  for(let y=44;y<84;y++)for(let x=14;x<114;x++)pixels[(y*128+x)*4+3]=255;
  assert.equal(helpers.proporcaoSilhuetaSprite(pixels,128,128),2.5);
  assert.equal(helpers.proporcaoSilhuetaSprite(new Uint8ClampedArray(16),2,2),0);
  assert.match(ENGINE,/img\.onload === carregamento && img\.currentSrc === url/);
  const css=fs.readFileSync(path.join(__dirname,'..','hp-dex','hp-dex.css'),'utf8');
  assert.match(css,/#hp-dex-app #charart\.hp-hero-wide-motion\s*\{\s*scale:\s*1\.10/);
  assert.match(css,/@media \(max-width: 600px\)\s*\{\s*#hp-dex-app #charart\.hp-hero-wide-motion\s*\{\s*scale:\s*1\.06/);
});

test('hero: decodificação de WebP exige animação e duas silhuetas horizontais, com fallback seguro',async()=>{
  const inicio=ENGINE.indexOf('  function gifModernoAladoLargo(');
  const fim=ENGINE.indexOf('  function atualizarImagem(',inicio);
  const url='https://raw.githubusercontent.com/PokeAPI/sprites/master/sprites/pokemon/versions/generation-ix/legends-za/22.webp';
  const asas={body_shape:{official_category:'Asas'}};
  const analisar=async(total,largos)=>{
    let indice=0,fechados=0,decoderFechado=false;
    const pixels=new Uint8ClampedArray(128*128*4);
    const ctx={drawImage(){pixels.fill(0);const largo=largos.includes(indice);for(let y=0;y<(largo?40:100);y++)for(let x=0;x<(largo?100:40);x++)pixels[(y*128+x)*4+3]=255;},getImageData(){return {data:pixels};}};
    class Decoder{
      static async isTypeSupported(){return true;}
      constructor(){this.tracks={ready:Promise.resolve(),selectedTrack:{frameCount:total}};}
      async decode({frameIndex}){indice=frameIndex;return {image:{displayWidth:128,displayHeight:128,close(){fechados++;}}};}
      close(){decoderFechado=true;}
    }
    const executar=vm.runInNewContext('(()=>{'+ENGINE.slice(inicio,fim)+'return analisarSpriteModernoLargo;})()',{
      ImageDecoder:Decoder,fetch:async()=>({ok:true,arrayBuffer:async()=>new ArrayBuffer(8)}),document:{createElement:()=>({getContext:()=>ctx})}
    });
    const result=await executar(url,asas);
    assert.equal(decoderFechado,true);
    if(total>1)assert.ok(fechados>=2);
    return result;
  };
  assert.equal(await analisar(1,[0]),false);
  assert.equal(await analisar(5,[0]),false);
  assert.equal(await analisar(5,[0,3]),true);
  const fallback=vm.runInNewContext('(()=>{'+ENGINE.slice(inicio,fim)+'return analisarSpriteModernoLargo;})()');
  assert.equal(await fallback(url,asas),false);
});

test('golpes usam a tabela da forma selecionada e não herdam categorias vazias',()=>{
  const inicio=ENGINE.indexOf('  function formaAtual(rec) {');
  const fim=ENGINE.indexOf('  function renderizarPagina()',inicio);
  const render=ENGINE.indexOf('  function renderizarMovimentos() {');
  const filtro=ENGINE.indexOf('    const moves = allMoves.filter',render);
  assert.ok(inicio>=0 && fim>inicio && render>=0 && filtro>render);
  const selecao=ENGINE.slice(render,filtro).replace('function renderizarMovimentos()','function selecionarMovimentos()')+'    return allMoves;\n  }';
  const ctx=vm.createContext({POKEDEX_DATA:{records:{sun:{moves_by_method:{level:['Tackle'],egg:['Bite']},forms:[{sprite:'alola',moves_by_method:{level:['Crunch'],egg:[]}},{sprite:'totem',moves_by_method:{level:['Hyper Fang']}},{sprite:'legacy'}]}}},CURRENT_GAME:'sun',CURRENT_METHOD:'level',SPRITE_ATUAL_FORMA:null});
  const get=vm.runInContext(ENGINE.slice(inicio,fim)+selecao+'\nselecionarMovimentos;',ctx);
  const names=()=>Array.from(get());
  assert.deepEqual(names(),['Tackle']);
  ctx.SPRITE_ATUAL_FORMA='alola';assert.deepEqual(names(),['Crunch']);
  ctx.CURRENT_METHOD='egg';assert.deepEqual(names(),[]);
  ctx.SPRITE_ATUAL_FORMA='totem';assert.deepEqual(names(),[]);
  ctx.CURRENT_METHOD='level';assert.deepEqual(names(),['Hyper Fang']);
  ctx.SPRITE_ATUAL_FORMA='legacy';assert.deepEqual(names(),['Tackle']);
  ctx.SPRITE_ATUAL_FORMA='indisponivel';assert.deepEqual(names(),['Tackle']);
});
