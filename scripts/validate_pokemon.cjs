'use strict';
function validate(data, schema, exists, slug) {
  const errors=new Map(),warnings=new Map();
  const issue=(id,msg)=>errors.set(id,msg),warn=(id,msg)=>warnings.set(id,msg);
  const object=x=>x!==null&&typeof x==="object"&&!Array.isArray(x);
  const present=x=>x!==null&&x!==undefined&&(typeof x!=="string"||x.trim().length>0);
  const str=x=>typeof x==="string"&&x.trim().length>0;
  const https=x=>typeof x==="string"&&/^https:\/\/[^/\s?#]+(?:[/?#]|$)/i.test(x)&&!/\s/.test(x);
  const must=(obj,fields,path)=>{for(const k of fields)if(!object(obj)||!present(obj[k]))issue(path+"."+k,"Campo obrigatório ausente ou vazio");};
  const image=(v,p,required)=>{if(!object(v)){(required?issue:warn)(p,"Imagem não cadastrada");return;}must(v,["url","alt"],p);if(!str(v.alt))issue(p+".alt","Texto alternativo inválido");link(v.url,p+".url");};
  const link=(url,p)=>{if(!https(url)){issue(p,"URL HTTPS inválida");return;}let m=url.match(/^https:\/\/raw\.githubusercontent\.com\/heypikachu\/data\/(?:refs\/heads\/)?main\/([^?#]+)(?:[?#].*)?$/i)||url.match(/^https:\/\/cdn\.jsdelivr\.net\/gh\/heypikachu\/data@main\/([^?#]+)(?:[?#].*)?$/i);
    if(m){let path;try{path=decodeURIComponent(m[1]);}catch{issue(p,"Caminho URL inválido");return;}if(!exists(path))issue(p,"Arquivo do H!P inexistente: "+path);}
    else if(/^https:\/\/github\.com\/[^/]+\/[^/]+\/blob\//i.test(url))issue(p,"URL de página GitHub, não de imagem direta");
  };
  if(!object(data)){issue("$","JSON deve ser objeto");return {errors,warnings};}
  must(data,schema.required_top,"$");
  if(data.schema!==1)issue("$.schema","Schema incompatível");
  if(data.species!==slug)issue("$.species","Slug não corresponde ao arquivo");
  if(typeof data.number!=="string"||!/^\d{4}$/.test(data.number)||Number(data.number)<1)issue("$.number","Número nacional deve ter quatro dígitos positivos");
  for(const key of ["types","egg_groups","evolution_line"])if(!Array.isArray(data[key])||!data[key].length)issue("$."+key,"Lista obrigatória vazia ou inválida");
  if(Array.isArray(data.evolution_line)&&!data.evolution_line.some(x=>Number(x?.number)===Number(data.number)))issue("$.evolution_line.self","Espécie não consta da linha evolutiva");
  must(data.japanese,["kanji","romaji","spelling"],"$.japanese");
  must(data.gender_ratio,["male","female"],"$.gender_ratio");
  const morph=data.morphology;
  if(!object(morph))issue("$.morphology","Morfologia deve ser objeto");
  else{
    const body=morph.body_shape,fp=morph.footprint;
    must(body,["name","description","official_category"],"$.morphology.body_shape");
    if(!object(body))issue("$.morphology.body_shape","Formato corporal não é objeto");
    else image(body.icon,"$.morphology.body_shape.icon",true);
    if(!object(fp))issue("$.morphology.footprint","Pegada obrigatória não cadastrada");
    else{
      must(fp,["name","description"],"$.morphology.footprint");
      if(fp.status==="absent"){if(!https(fp.source))issue("$.morphology.footprint.source","Ausência de pegada exige fonte de comprovação");if(fp.icon)issue("$.morphology.footprint.icon","Ausência confirmada não deve possuir imagem");}
      else{if(fp.status&&fp.status!=="present")issue("$.morphology.footprint.status","Pegada pendente ou status inválido");image(fp.icon,"$.morphology.footprint.icon",true);}
    }
  }
  const names=new Set();
  if(!object(data.records)||!Object.keys(data.records).length)issue("$.records","Registros de jogos vazios");
  else for(const [key,r] of Object.entries(data.records)){
    const p="$.records."+key;
    if(!object(r)){issue(p,"Registro não é objeto");continue;}
    // Uma espécie inicial/final pode não ter evolução anterior/posterior.
    const line=Array.isArray(data.evolution_line)?data.evolution_line:[];
    const isFirst=line.length>0&&Number(line[0]?.number)===Number(data.number);
    const isLast=line.length>0&&Number(line[line.length-1]?.number)===Number(data.number);
    // Gerações I/II usam Stat Experience; Let's Go usa outro sistema de atributos.
    const noModernEV=/^(I|II|1|2)$/i.test(String(r.gen||"").trim())||
      ["lets-go-pikachu","lets-go-eevee"].includes(key);
    must(r,schema.required_record.filter(k=>!(
      (k==="evolves_from"&&isFirst&&Object.hasOwn(r,k)&&(r[k]===""||r[k]===null))||
      (k==="evolves_to"&&isLast&&Object.hasOwn(r,k)&&(r[k]===""||r[k]===null))||
      (k==="ev_yield"&&noModernEV&&r.ev_yield==null)
    )),p);
    if(!Array.isArray(r.stats)||!Array.isArray(r.stat_names)||r.stats.length!==r.stat_names.length||![5,6].includes(r.stats.length)||r.stats.some(x=>!Number.isFinite(x)||x<=0))issue(p+".stats","Atributos inválidos ou desalinhados");
    if(!(noModernEV&&r.ev_yield==null)&&(!Array.isArray(r.ev_yield)||r.ev_yield.length!==6||r.ev_yield.some(x=>!Number.isInteger(x)||x<0)))issue(p+".ev_yield","EVs inválidos");
    for(const k of ["types","forms","defenses","encounters"])if(!Array.isArray(r[k]))issue(p+"."+k,"Deve ser lista");
    if(!Array.isArray(r.forms)||!r.forms.length)issue(p+".forms","Forma padrão ausente");
    else for(const [i,f] of r.forms.entries()){
      const q=p+".forms."+String(f?.name||i);
      must(f,["name","sprite","types"],q);
      if(str(f?.name))names.add(f.name.toLowerCase().trim());
      if(f?.sprite)link(f.sprite,q+".sprite");
    }
    for(const k of ["sprite","sprite_shiny"])if(r[k])link(r[k],p+"."+k);
    if(!object(r.moves_by_method))issue(p+".moves_by_method","Golpes por método ausentes");
    else for(const method of schema.move_methods){
      const optional=(schema.optional_move_methods||[]).includes(method)||
        (method==="tr"&&!["sword","shield"].includes(key));
      if(optional&&!Object.hasOwn(r.moves_by_method,method))continue;
      if(!Array.isArray(r.moves_by_method[method]))issue(p+".moves_by_method."+method,"Método deve ser lista, ainda que vazia");
    }
  }
  const normalize=s=>String(s).toLowerCase().trim().split(/\s+/).sort().join(" ");
  const normalizedNames=new Set([...names].map(normalize));
  const requireForm=f=>{if(!normalizedNames.has(normalize(f)))issue("$.forms."+normalize(f),"Forma especial ausente: "+f);};
  for(const f of schema.known_forms[data.number]||[])requireForm(f);
  const audit=data.audit;
  if(!object(audit))issue("$.audit","Auditoria obrigatória");
  else{
    must(audit,["status","review_date","notes"],"$.audit");
    if(!Array.isArray(audit.sources)||new Set(audit.sources.filter(https).map(x=>x.split("/")[2])).size<2)issue("$.audit.sources","Registrar pelo menos duas fontes de pesquisa distintas");
    const fr=audit.form_review;
    if(!object(fr)||!Array.isArray(fr.forms)||!https(fr.source)||fr.status!=="reviewed")issue("$.audit.form_review","Pesquisa de formas especiais obrigatória: status reviewed, forms e source");
    else for(const f of fr.forms)requireForm(f);
  }
  const media=data.media_appearances;
  if(!object(media))issue("$.media_appearances","Aparições devem ser objeto");
  else for(const cat of schema.media_categories){
    const p="$.media_appearances."+cat,entries=media[cat];
    if(!Array.isArray(entries)){issue(p,"Categoria obrigatória deve ser lista");continue;}
    if(!entries.length&&!(object(audit?.empty_media_review)&&https(audit.empty_media_review[cat])))issue(p+".empty","Categoria vazia exige fonte de revisão em audit.empty_media_review");
    const seen=new Set();
    for(const [i,e] of entries.entries()){
      const key=e?.[cat==="anime"?"episode_code":"code"],q=p+"."+String(key||e?.title_en||e?.title||i);
      if(!object(e)){issue(q,"Aparição inválida");continue;}
      must(e,schema.media_fields,q);
      if(!str(key))issue(q+".code","Identificador individual obrigatório");
      else if(seen.has(key))warn(q+".duplicate","Código repetido; conferir múltiplas aparições");
      seen.add(key);
      if((cat==="films"||cat==="animations")&&(!Number.isInteger(e.year)||e.year<1900))issue(q+".year","Ano de lançamento inválido ou ausente");
      if(cat==="manga"&&!str(e.series))issue(q+".series","Série do mangá ausente");
      image(e.image,q+".image",false);
    }
  }
  const spin=data.spin_off_games?.entries;
  if(!Array.isArray(spin))issue("$.spin_off_games.entries","Lista de jogos derivados ausente");
  else for(const [i,e] of spin.entries()){const p="$.spin_off_games.entries."+String(e?.game||i);must(e,["game","year","category","description"],p);image(e?.icon,p+".icon",false);}
  return {errors,warnings};
}

function regressions(oldData,newData){
  const found=[];const obj=x=>x!==null&&typeof x==="object"&&!Array.isArray(x);
  const stable=(x,path)=>{if(!obj(x))return null;if(path.includes(".moves_by_method."))return x.name?JSON.stringify([x.name,x.method||"",x.machine||"",x.level??""]):null;
    if(path.endsWith(".forms"))return x.name||null;
    if(path.endsWith(".evolution_line"))return x.number!==undefined?String(x.number):null;
    if(path.endsWith(".encounters"))return x.location?JSON.stringify([x.pokemon||"",x.location,x.method||"",x.details||""]):null;
    if(path.endsWith(".defenses"))return x.type||null;
    if(path.endsWith(".entries"))return x.game||null;
    if(path.includes(".media_appearances."))return x.episode_code||x.code||x.appearance||x.title_en||x.title||null;
    return null;};
  function walk(a,b,p){
    if(p==="$.audit"||p.startsWith("$.audit."))return;
    if(a===null||a===undefined)return;
    if(b===null||b===undefined||(typeof a==="string"&&a.trim()&&typeof b==="string"&&!b.trim())){found.push(p+" — dado removido/esvaziado");return;}
    if(Array.isArray(a)){if(!Array.isArray(b)){found.push(p+" — lista removida");return;}
      if(b.length<a.length)found.push(p+" — lista reduzida de "+a.length+" para "+b.length);
      const keyed=a.every(x=>stable(x,p)!==null)&&b.every(x=>stable(x,p)!==null);
      if(keyed){const available=b.map(x=>({x,key:stable(x,p),used:false}));for(const x of a){const key=stable(x,p),i=available.findIndex(y=>!y.used&&y.key===key);if(i<0){found.push(p+"["+key+"] — registro removido ou renomeado");continue;}available[i].used=true;walk(x,available[i].x,p+"["+key+"]");}}
      else if(a.every(x=>typeof x==="string"||typeof x==="number")&&b.every(x=>typeof x==="string"||typeof x==="number")&&!/\.(stats|ev_yield|stat_names)$/.test(p)){for(const x of a)if(!b.includes(x))found.push(p+"["+x+"] — valor removido");}
      return;
    }
    if(obj(a)){if(!obj(b)){found.push(p+" — objeto substituído");return;}for(const k of Object.keys(a))walk(a[k],b[k],p+"."+k);}
  }
  walk(oldData,newData,"$");return [...new Set(found)];
}

function compareIssues(before,after){return {blocking:[...after.errors].filter(([k,msg])=>before?.errors.get(k)!==msg),legacy:[...after.errors].filter(([k,msg])=>before?.errors.get(k)===msg),warnings:[...after.warnings]};}
function selectFiles(changed,all){
  const valid=f=>/^pokemon\/[^/]+\.json$/.test(f);
  return [...new Set(changed.some(f=>f.startsWith("pokemon/media/"))?[...changed.filter(valid),...all.filter(valid)]:changed.filter(valid))];
}

function selftest(schema,validate,regressions,compareIssues){
  let n=0;const eq=(ok,msg)=>{if(!ok)throw Error(msg);n++;};
  const icon={url:"https://raw.githubusercontent.com/heypikachu/data/main/pokemon/media/test.png",alt:"Teste"};
  const data=Object.fromEntries(schema.required_top.map(k=>[k,"test"]));
  Object.assign(data,{schema:1,species:"teste",name:"Teste",number:"0999",types:["Inseto"],egg_groups:["Inseto"],evolution_line:[{name:"Teste",number:999}],japanese:{kanji:"テスト",romaji:"Tesuto",spelling:"Test"},gender_ratio:{male:50,female:50},morphology:{body_shape:{name:"Corpo",description:"Descrição",official_category:"Inseto",icon},footprint:{name:"Pegada",description:"Descrição",icon}},records:{rb:{...Object.fromEntries(schema.required_record.map(k=>[k,"test"])),stats:[1,2,3,4,5],stat_names:["a","b","c","d","e"],ev_yield:[0,0,0,0,0,0],types:["Inseto"],forms:[{name:"Teste",sprite:icon.url,types:["Inseto"]}],defenses:[],encounters:[],sprite:icon.url,sprite_shiny:icon.url,moves_by_method:Object.fromEntries(schema.move_methods.map(k=>[k,[]]))}},media_appearances:Object.fromEntries(schema.media_categories.map(c=>[c,[{code:"X1",episode_code:"EP001",title_pt:"Título",title_en:"Title",title_ja:"タイトル",description:"Descrição",year:2000,series:"Série"}]])),spin_off_games:{entries:[]},unavailable_games:[],audit:{status:"partial",review_date:"30/11/2026",notes:"Teste",sources:["https://a.example/x","https://b.example/x"],form_review:{status:"reviewed",source:"https://a.example/x",forms:[]}}});
  const copy=x=>JSON.parse(JSON.stringify(x));const run=x=>validate(x,schema,()=>true,"teste");
  eq(run(data).errors.size===0,"Ficha válida rejeitada");eq(run(data).warnings.size===4,"Capturas ausentes devem ser avisos");
  let d=copy(data);delete d.morphology.footprint;eq(run(d).errors.has("$.morphology.footprint"),"Pegada ausente não bloqueou");
  d=copy(data);d.morphology.footprint={status:"absent",name:"Sem pegada",description:"Comprovado",source:"https://a.example/x"};eq(run(d).errors.size===0,"Ausência documentada rejeitada");
  delete d.morphology.footprint.source;eq(run(d).errors.has("$.morphology.footprint.source"),"Ausência sem fonte aceita");
  d=copy(data);delete d.media_appearances.films[0].title_ja;eq(run(d).errors.size===1,"Título JP ausente não bloqueou");
  eq(compareIssues(run(d),run(d)).blocking.length===0,"Pendência antiga bloqueou correção");
  eq(compareIssues(run(data),run(d)).blocking.length===1,"Nova pendência não bloqueou");
  eq(validate(data,schema,()=>false,"teste").errors.has("$.morphology.footprint.icon.url"),"Imagem inexistente não bloqueou");
  d=copy(data);d.records.rb.forms.push({name:"Mega Teste",sprite:icon.url,types:["Inseto"]});eq(regressions(d,data).some(x=>x.includes("Mega Teste")),"Remoção de forma não detectada");
  d=copy(data);d.media_appearances.anime[0].image=icon;eq(regressions(d,data).some(x=>x.includes(".image")),"Remoção de cena não detectada");
  d=copy(data);d.records.rb.stats[0]=10;eq(regressions(data,d).length===0,"Correção de atributo bloqueada");
  d=copy(data);d.audit.form_review.forms=["Mega Teste"];eq(run(d).errors.has("$.forms.mega teste"),"Forma pesquisada ausente não bloqueou");
  d=copy(data);d.media_appearances.manga=[];eq(run(d).errors.has("$.media_appearances.manga.empty"),"Categoria vazia aceita sem fonte");
  d=copy(data);d.media_appearances.manga=[];d.audit.empty_media_review={manga:"https://a.example/x"};eq(run(d).errors.size===0,"Categoria vazia com fonte rejeitada");
  d=copy(data);delete d.records.rb.moves_by_method.tm;eq(run(d).errors.has("$.records.rb.moves_by_method.tm"),"Método de golpe ausente aceito");
  eq(compareIssues({errors:new Map([["image","Caminho antigo inválido"]])},{errors:new Map([["image","Novo caminho inválido"]]),warnings:new Map()}).blocking.length===1,"Novo caminho inválido confundido com dívida antiga");
  eq(selectFiles(["pokemon/media/test.png"],["pokemon/a.json","pokemon/b.json","pokemon/media/test.png"]).length===2,"Mudança de mídia não acionou auditoria das referências");
  eq(selectFiles(["pokemon/a.json","hp-dex/hp-dex.js"],["pokemon/a.json","pokemon/b.json"]).join(",")==="pokemon/a.json","Correção pontual não foi isolada");
  d=copy(data);d.records.rb.evolves_from="";d.records.rb.evolves_to=null;eq(run(d).errors.size===0,"Evolução inexistente de espécie inicial/final rejeitada");
  d=copy(data);d.evolution_line.unshift({name:"Anterior",number:998});d.records.rb.evolves_from="";eq(run(d).errors.has("$.records.rb.evolves_from"),"Evolução anterior real omitida");
  d=copy(data);d.records.rb.gen="I";delete d.records.rb.ev_yield;eq(run(d).errors.size===0,"EV moderno exigido na geração I");
  d=copy(data);d.records.rb.gen="II";delete d.records.rb.ev_yield;eq(run(d).errors.size===0,"EV moderno exigido na geração II");
  d=copy(data);d.records["lets-go-pikachu"]=d.records.rb;delete d.records.rb;d.records["lets-go-pikachu"].gen="VII";delete d.records["lets-go-pikachu"].ev_yield;eq(run(d).errors.size===0,"EV moderno exigido em Let's Go");
  d=copy(data);d.records.rb.gen="III";delete d.records.rb.ev_yield;eq(run(d).errors.has("$.records.rb.ev_yield"),"EV obrigatório omitido em geração III");
  d=copy(data);delete d.records.rb.moves_by_method.evolution;delete d.records.rb.moves_by_method.other;delete d.records.rb.moves_by_method.tr;eq(run(d).errors.size===0,"Métodos não aplicáveis exigidos");
  d=copy(data);d.records.sword=d.records.rb;delete d.records.rb;delete d.records.sword.moves_by_method.tr;eq(run(d).errors.has("$.records.sword.moves_by_method.tr"),"TR ausente em Sword");
  d=copy(data);d.records.rb.moves_by_method.other="inválido";eq(run(d).errors.has("$.records.rb.moves_by_method.other"),"Método opcional com tipo incorreto aceito");
  return n;
}

const fs=require('node:fs'),path=require('node:path'),cp=require('node:child_process');
const schema=require('../pokemon-schema.json');
const root=path.resolve(__dirname,'..');
const git=(args)=>cp.execFileSync('git',args,{cwd:root,encoding:'utf8',maxBuffer:64*1024*1024});
function readJSON(file){return JSON.parse(fs.readFileSync(file,'utf8'));}
function main(){
  const args=process.argv.slice(2), baseIndex=args.indexOf('--base'), base=baseIndex>=0?args[baseIndex+1]:null;
  if(args.includes('--self-test')){console.log('Testes aprovados:',selftest(schema,validate,regressions,compareIssues));return;}
  if(!base&&!args.includes('--all'))throw Error('Use --base SHA ou --all (auditoria estrita).');
  if(base&&!/^[a-f0-9]{7,40}$/i.test(base))throw Error('Base Git inválida');
  const all=fs.readdirSync(path.join(root,'pokemon')).filter(f=>f.endsWith('.json')).map(f=>'pokemon/'+f);
  const changed=base?git(['diff','--name-only','--no-renames',base,'HEAD','--','pokemon/']).trim().split(/\r?\n/):all;
  const files=base?selectFiles(changed,all):all;
  const basePaths=base?new Set(git(['ls-tree','-r','--name-only',base]).split(/\r?\n/)):new Set();
  const exists=p=>!p.includes('..')&&fs.existsSync(path.join(root,p))&&fs.statSync(path.join(root,p)).isFile();
  const reports=[];
  for(const file of files){
    const slug=path.basename(file,'.json');
    if(!exists(file)){reports.push({file,blocking:[['$','Ficha removida']],legacy:[],warnings:[]});continue;}
    try{
      const data=readJSON(path.join(root,file)),now=validate(data,schema,exists,slug);
      let before=null,oldData=null;
      if(base&&basePaths.has(file)){oldData=JSON.parse(git(['show',base+':'+file]));before=validate(oldData,schema,p=>basePaths.has(p),slug);}
      const result=compareIssues(before,now);
      if(oldData)for(const r of regressions(oldData,data))result.blocking.push(['regressão',r]);
      reports.push({file,...result});
    }catch(error){reports.push({file,blocking:[['$','Falha de leitura/validação: '+error.message]],legacy:[],warnings:[]});}
  }
  const totals={files:reports.length,blocking:reports.reduce((a,r)=>a+r.blocking.length,0),legacy:reports.reduce((a,r)=>a+r.legacy.length,0),warnings:reports.reduce((a,r)=>a+r.warnings.length,0)};
  const report={schema:1,base,totals,files:reports};
  fs.writeFileSync(path.join(root,'dex-quality-report.json'),JSON.stringify(report,null,2)+'\n');
  for(const r of reports){console.log(r.file, 'bloqueios:',r.blocking.length,'pendências anteriores:',r.legacy.length,'avisos:',r.warnings.length);for(const [p,msg] of r.blocking)console.error('ERRO',p,msg);}
  console.log(JSON.stringify(totals));
  if(totals.blocking)process.exitCode=1;
}
module.exports={validate,regressions,compareIssues,selftest};
if(require.main===module){try{main();}catch(e){console.error(e.message);process.exitCode=1;}}
