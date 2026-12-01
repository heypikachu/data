'use strict';
// H!P: preparação e validação local de pegadas PNG. Sem dependências externas.
const fs=require('node:fs'),path=require('node:path'),zlib=require('node:zlib'),assert=require('node:assert/strict');
const root=path.resolve(__dirname,'..');
const dir='pokemon/media/footprints/';
const prefix='https://raw.githubusercontent.com/heypikachu/data/main/';
const sig=Buffer.from([137,80,78,71,13,10,26,10]);
function crc(b){let c=0xffffffff;for(const x of b){c^=x;for(let i=0;i<8;i++)c=(c>>>1)^((c&1)?0xedb88320:0);}return (c^0xffffffff)>>>0;}
function chunk(name,data){const t=Buffer.from(name),n=Buffer.alloc(4),c=Buffer.alloc(4);n.writeUInt32BE(data.length);c.writeUInt32BE(crc(Buffer.concat([t,data])));return Buffer.concat([n,t,data,c]);}
function decode(b){
  if(!Buffer.isBuffer(b)||b.length>4*1024*1024||!b.subarray(0,8).equals(sig))throw Error('PNG inválido');
  let at=8,hdr,palette,trans,parts=[],ended=false;
  while(at+12<=b.length){const n=b.readUInt32BE(at),end=at+12+n;if(end>b.length)throw Error('PNG truncado');
    const t=b.toString('ascii',at+4,at+8),d=b.subarray(at+8,at+8+n);
    if(crc(b.subarray(at+4,at+8+n))!==b.readUInt32BE(at+8+n))throw Error('CRC PNG inválido');
    if(t==='IHDR'){if(at!==8||n!==13||hdr)throw Error('IHDR inválido');hdr=d;}
    else if(t==='PLTE')palette=d;else if(t==='tRNS')trans=d;else if(t==='IDAT')parts.push(d);
    else if(t==='IEND'){if(n!==0||end!==b.length)throw Error('IEND inválido');ended=true;break;}
    else if(t==='acTL')throw Error('Pegada deve ser PNG estático');
    at=end;
  }
  if(!hdr||!ended||!parts.length)throw Error('PNG incompleto');
  const w=hdr.readUInt32BE(0),h=hdr.readUInt32BE(4),depth=hdr[8],type=hdr[9];
  const channels=({0:1,2:3,3:1,4:2,6:4})[type];
  if(!w||!h||w>512||h>512||!channels||hdr[10]||hdr[11]||hdr[12]||!([0,3].includes(type)?[1,2,4,8].includes(depth):depth===8))throw Error('Formato PNG não suportado; use PNG não entrelaçado de até 512 px');
  if(type===3&&(!palette||!palette.length||palette.length%3||palette.length>768))throw Error('Paleta inválida');
  const stride=Math.ceil(w*channels*depth/8),bpp=Math.max(1,Math.ceil(channels*depth/8)),expected=(stride+1)*h;
  const raw=zlib.inflateSync(Buffer.concat(parts),{maxOutputLength:expected});
  if(raw.length!==expected)throw Error('Dados PNG incompletos');
  const pixels=Buffer.alloc(w*h*4);let previous=Buffer.alloc(stride);
  const paeth=(a,b,c)=>{const p=a+b-c,pa=Math.abs(p-a),pb=Math.abs(p-b),pc=Math.abs(p-c);return pa<=pb&&pa<=pc?a:pb<=pc?b:c;};
  for(let y=0;y<h;y++){const start=y*(stride+1),f=raw[start],row=Buffer.alloc(stride);if(f>4)throw Error('Filtro inválido');
    for(let i=0;i<stride;i++){const a=i>=bpp?row[i-bpp]:0,b=previous[i],c=i>=bpp?previous[i-bpp]:0;row[i]=(raw[start+1+i]+[0,a,b,Math.floor((a+b)/2),paeth(a,b,c)][f])&255;}
    const sample=i=>depth===8?row[i]:(row[Math.floor(i*depth/8)]>>(8-depth-(i*depth%8)))&((1<<depth)-1);
    for(let x=0;x<w;x++){let r,g,b,a=255;const p=x*channels,v=sample(p);
      if(type===3){if(v*3+2>=palette.length)throw Error('Índice de paleta inválido');r=palette[v*3];g=palette[v*3+1];b=palette[v*3+2];a=trans?.[v]??255;}
      else if(type===0||type===4){r=g=b=Math.round(v*255/((1<<depth)-1));if(type===4)a=sample(p+1);else if(trans&&trans.length===2&&trans.readUInt16BE(0)===v)a=0;}
      else{r=v;g=sample(p+1);b=sample(p+2);if(type===6)a=sample(p+3);else if(trans&&trans.length===6&&r===trans.readUInt16BE(0)&&g===trans.readUInt16BE(2)&&b===trans.readUInt16BE(4))a=0;}
      const q=(y*w+x)*4;pixels.set([r,g,b,a],q);
    }previous=row;
  }return {w,h,type,depth,pixels};
}
function encode({w,h,pixels}){const hdr=Buffer.alloc(13);hdr.writeUInt32BE(w,0);hdr.writeUInt32BE(h,4);hdr[8]=8;hdr[9]=6;const raw=Buffer.alloc(h*(w*4+1));for(let y=0;y<h;y++)pixels.copy(raw,y*(w*4+1)+1,y*w*4,(y+1)*w*4);return Buffer.concat([sig,chunk('IHDR',hdr),chunk('IDAT',zlib.deflateSync(raw)),chunk('IEND',Buffer.alloc(0))]);}
function checkImage(buf){const d=decode(buf);if(d.type!==6||d.depth!==8)throw Error('PNG deve ser RGBA de 8 bits');let visible=0,clear=0,dark=0;
  for(let i=0;i<d.pixels.length;i+=4){const a=d.pixels[i+3];if(!a)clear++;if(a){visible++;if(a>=128&&Math.max(...d.pixels.subarray(i,i+3))<=180)dark++;}}
  if(!visible||!clear||!dark)throw Error('Pegada vazia, opaca ou sem silhueta escura identificável');return d;
}
function prepare(buf,whiteBackground=false){const d=decode(buf);let hasAlpha=false,colors=new Set();
  for(let i=0;i<d.pixels.length;i+=4){const [r,g,b,a]=d.pixels.subarray(i,i+4);if(a===0)hasAlpha=true;else colors.add([r,g,b].join(','));}
  if(!hasAlpha){
    if(!whiteBackground)throw Error('Imagem opaca: confirme o fundo branco original com --white-background');
    if(colors.size!==2||!colors.has('255,255,255')||![...colors].every(c=>{const [r,g,b]=c.split(',').map(Number);return r===g&&g===b;}))throw Error('Fundo opaco não é uma silhueta bicolor branca/cinza verificável; revisão necessária');
    for(let i=0;i<d.pixels.length;i+=4)if(d.pixels[i]===255&&d.pixels[i+1]===255&&d.pixels[i+2]===255)d.pixels[i+3]=0;
  }
  // Não redimensionar, suavizar ou inventar pixels. Só remover fundo confirmado.
  const out=encode(d);checkImage(out);return out;
}
const isHTTPS=s=>typeof s==='string'&&/^https:\/\/[^/\s?#]+(?:[/?#]|$)/i.test(s)&&!/\s/.test(s);
function validateFootprint(data,read){const fp=data?.morphology?.footprint,n=data?.number;
  if(typeof n!=='string'||!/^\d{4}$/.test(n)||Number(n)<1)throw Error('Número nacional inválido');
  if(!fp||typeof fp!=='object'||!String(fp.name||'').trim()||!String(fp.description||'').trim())throw Error('Pegada não cadastrada');
  if(!isHTTPS(fp.source))throw Error('Referência original HTTPS obrigatória');
  if(fp.status==='absent'){if(fp.icon)throw Error('Ausência confirmada não deve possuir imagem');return 'absent';}
  if(fp.status&&fp.status!=='present')throw Error('Pegada pendente ou status inválido');
  const filename='F'+n+'.png',p=dir+filename;
  if(fp.icon?.url!==prefix+p||fp.icon?.name!==filename||!String(fp.icon?.alt||'').trim())throw Error('Pegada deve usar o PNG próprio H!P '+p);
  checkImage(read(p));return 'present';
}
function selftest(){
  const blank={w:4,h:4,pixels:Buffer.alloc(64)};const d={w:4,h:4,pixels:Buffer.alloc(64)};d.pixels.set([98,98,98,255],4*5);
  const good=encode(d),opaque=encode({...blank,pixels:Buffer.alloc(64,255)});
  assert.equal(checkImage(good).pixels[23],255);
  assert.throws(()=>checkImage(encode(blank)));assert.throws(()=>checkImage(opaque));assert.throws(()=>checkImage(good.subarray(0,20)));
  const corrupted=Buffer.from(good);corrupted[20]^=1;assert.throws(()=>checkImage(corrupted));
  const bicolor=Buffer.alloc(64,255);bicolor.set([98,98,98,255],20);const orig=encode({w:4,h:4,pixels:bicolor});assert.throws(()=>prepare(orig));assert.deepEqual(decode(prepare(orig,true)).pixels.filter((_,i)=>i%4===3),d.pixels.filter((_,i)=>i%4===3));
  assert.throws(()=>prepare(opaque,true));
  // Original bicolor indexado de 16×16: pixels da silhueta não podem mudar.
  const source=Buffer.from('iVBORw0KGgoAAAANSUhEUgAAABAAAAAQAQMAAAAlPW0iAAAABlBMVEX///9iYmLq5sVhAAAAIUlEQVQImWNgAAMWARDiswAh9g9QxPyAgfEAFDE0gBEDAJRWB8CEkp4UAAAAAElFTkSuQmCC','base64');
  const src=decode(source),dst=checkImage(prepare(source,true));
  assert.equal(dst.w,src.w);assert.equal(dst.h,src.h);
  for(let i=0;i<src.pixels.length;i+=4){assert.equal(dst.pixels[i+3],src.pixels[i]===255?0:255);if(dst.pixels[i+3])assert.deepEqual(dst.pixels.subarray(i,i+3),src.pixels.subarray(i,i+3));}

  const fp={name:'Pegada',description:'Original',source:'https://example.org/original',icon:{name:'F0001.png',url:prefix+dir+'F0001.png',alt:'Pegada'}};
  const item={number:'0001',morphology:{footprint:fp}};assert.equal(validateFootprint(item,()=>good),'present');
  assert.throws(()=>validateFootprint(item,()=>opaque));assert.throws(()=>validateFootprint(item,()=>{throw Error('Arquivo ausente');}));
  assert.throws(()=>validateFootprint({...item,morphology:{footprint:{...fp,icon:{...fp.icon,url:'https://example.org/F0001.png'}}}},()=>good));
  assert.throws(()=>validateFootprint({...item,morphology:{footprint:{...fp,icon:{...fp.icon,name:'F0002.png'}}}},()=>good));
  assert.equal(validateFootprint({...item,morphology:{footprint:{name:'Sem pegada',description:'Registro vazio confirmado',status:'absent',source:fp.source}}},()=>{throw Error('não ler');}),'absent');
  assert.throws(()=>validateFootprint({...item,morphology:{footprint:{name:'Sem pegada',description:'Pendente',status:'absent'}}},()=>good));
  console.log('Testes de pegadas aprovados');
}
async function main(){const args=process.argv.slice(2),flag=k=>{const i=args.indexOf(k);return i<0?null:args[i+1];};
  if(args.includes('--self-test'))return selftest();
  if(args.includes('--check-all')){let valid=0,absent=0,bad=0;for(const f of fs.readdirSync(path.join(root,'pokemon')).filter(f=>f.endsWith('.json'))){try{const d=JSON.parse(fs.readFileSync(path.join(root,'pokemon',f),'utf8'));const result=validateFootprint(d,p=>fs.readFileSync(path.join(root,p)));if(result==='absent')absent++;else valid++;}catch(e){bad++;console.error(f+': '+e.message);}}
    console.log(JSON.stringify({valid,absent,bad}));if(bad)process.exitCode=1;return;}
  const species=flag('--prepare');if(!species||!/^[a-z0-9-]+$/.test(species))throw Error('Use --check-all, --self-test ou --prepare SLUG --url URL_HTTPS [--source URL_REFERENCIA] [--white-background]; alternativa --input ARQUIVO --source URL_REFERENCIA');
  const json=path.join(root,'pokemon',species+'.json'),data=JSON.parse(fs.readFileSync(json,'utf8')),fp=data.morphology?.footprint;
  if(!fp||fp.status==='absent'||!/^\d{4}$/.test(data.number))throw Error('Pegada presente e número válidos devem estar cadastrados no JSON');
  const input=flag('--input'),url=flag('--url')||(!input?fp.icon?.url:null),source=flag('--source')||fp.source||url;
  if(!isHTTPS(source)||(!input&&!isHTTPS(url)))throw Error('Informe referência original e PNG de origem');
  let original;if(input)original=fs.readFileSync(input);else{const response=await fetch(url,{signal:AbortSignal.timeout(20000),redirect:'follow'});if(!response.ok||!isHTTPS(response.url))throw Error('Falha ao obter PNG original: '+response.status);original=Buffer.from(await response.arrayBuffer());}
  const out=prepare(original,args.includes('--white-background')),name='F'+data.number+'.png',dest=path.join(root,dir,name);
  const next={...fp,status:'present',source,icon:{...fp.icon,name,url:prefix+dir+name,alt:fp.icon?.alt||'Pegada original de '+data.name}};
  data.morphology.footprint=next;validateFootprint(data,()=>out);
  fs.mkdirSync(path.dirname(dest),{recursive:true});if(fs.existsSync(dest)&&!fs.readFileSync(dest).equals(out)&&!args.includes('--replace'))throw Error('Pegada já existe com bytes diferentes; revise antes de usar --replace');
  fs.writeFileSync(dest,out);fs.writeFileSync(json,JSON.stringify(data,null,2)+'\n');console.log('Pegada preparada e JSON vinculado: '+dir+name);
}
module.exports={decode,encode,prepare,checkImage,validateFootprint};
if(require.main===module)main().catch(e=>{console.error(e.message);process.exitCode=1;});
