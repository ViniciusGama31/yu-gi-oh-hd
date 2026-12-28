// Recortes do verso do visualizador. Ajusta somente a disposição dos pixels da arte 457.
const fs = require('node:fs')
const path = require('node:path')
const sharp = require('sharp')
const assert = require('node:assert/strict')
const {createHash} = require('node:crypto')
const b = path.join(__dirname,'build-502')
const temp = path.join(b,'teste/mods/yu-gi-oh-hd')
const out = path.join(temp,'textures')
const base = path.join(b,'base')
const baseline = JSON.parse(fs.readFileSync(path.join(b,'original.json'))).hashes
const original = path.join(__dirname,'geracoes/457-ia.png')
// As quatro primeiras colunas descrevem o retângulo em escala original. As duas últimas
// selecionam seu índice nas molduras das cartas e na tela de senha, respectivamente.
const pieces = [
  [0,0,128,128,3,0], [128,0,16,128,4,2], [128,128,16,72,5,3],
  [0,192,64,8,6,4], [64,192,64,8,7,5], [0,128,128,64,10,1]
]
// O inventário identifica a revisão de partida. Valide a cópia em cache mesmo quando a
// origem não precisar ser lida novamente para evitar misturar revisões.
function stock(k) {
  const local=path.join(base,k)
  if(!fs.existsSync(local)){
    if (!process.env.YFM_HD_BASE) throw new Error('Informe YFM_HD_BASE com o diretório da revisão de origem.')
    const live=path.join(process.env.YFM_HD_BASE,k)
    fs.mkdirSync(path.dirname(local),{recursive:true})
    fs.copyFileSync(live,local)
  }
  const bytes=fs.readFileSync(local)
  assert.equal(createHash('sha256').update(bytes).digest('hex'),baseline[k],k)
  return bytes
}
// Cada parte é projetada em uma grade 8 x 8. A coordenada final é inclusiva.
// Compense o texel perdido na primeira coluna e linha, antes da amostragem.
// O restante da arte é copiado sem reamostragem e sem deslocar as junções.
function sourceSpan(length) {
  // A primeira célula da malha projetada perde 1 texel. Em 4×,
  // quatro colunas/linhas são repetidas; na faixa de 8 texels a
  // primeira célula inteira lê a mesma linha. Inverta esse avanço.
  const head=length/8, spans=Array.from({length},()=>[])
  for(let pos=0;pos<length;pos++) {
    const uv = pos < head ? Math.floor(pos*(head-4)/head) : pos-4
    spans[uv].push(pos)
  }
  return spans
}
async function project(buf,dy){
  const {data, info:{width,height}}=await sharp(buf).ensureAlpha().raw().toBuffer({resolveWithObject:true})
  const out=Buffer.alloc(data.length), xs=sourceSpan(width), ys=sourceSpan(height)
  for(let y=0;y<height-4;y++)for(let x=0;x<width-4;x++){
    const dst=4*(y*width+x), u=xs[x]
    // A primeira célula inferior só pode exibir uma linha. Use a
    // mediana do intervalo também na beirada direita, que pertence
    // a outra peça. A junção do filete fica na mesma linha até o canto.
    const globalY=dy*4+ys[y][0]
    const v=(globalY>=768 && globalY<=772) ? [770-dy*4] : ys[y]
    if(u.length===1 && v.length===1){
      out.writeUInt32LE(data.readUInt32LE(4*(v[0]*width+u[0])),dst)
      continue
    }
    for(let k=0;k<4;k++){
      let sum=0
      for(let row of v)for(let col of u)sum+=data[4*(row*width+col)+k]
      out[dst+k]=Math.round(sum/(u.length*v.length))
    }
  }
  return sharp(out,{raw:{width,height,channels:4}}).png().toBuffer()
}
// A revisão gera um conjunto de recortes e manifestos dentro de build-502. As dimensões
// corrigidas são compartilhadas entre as seis molduras e a visualização da senha.
async function main(){
  const src=await sharp(original).resize(560,784,{fit:'fill'}).ensureAlpha()
    .extend({right:16,bottom:16,background:'#00000000'}).png().toBuffer()
  fs.writeFileSync(path.join(b,'base457.png'),src)
  const entries=JSON.parse(stock('textures/manifest.json'))
  let n=0,files=new Set()
  for(const [x,y,w,h,idx,pw] of pieces){
    let buf=await sharp(src).extract({left:4*x,top:4*y,width:4*w,height:4*h}).png().toBuffer()
    buf=await project(buf,y)
    const names=['monster','magic','trap','ritual','orange','purple'].map(k=>'sheets/complementos/molduras/frame_'+k+'-'+idx+'.png')
    names.push('sheets/complementos/senha/verso-'+pw+'.png')
    for(const name of names){
      const aliases=entries.filter(e=>e.file===name)
      assert(aliases.length>0)
      for(const e of aliases){
        assert(e.bpp===8 && e.stride===64 && e.crop_left===0)
        if(e.width!==w||e.rows!==h){
          assert((e.width===14&&w===16&&e.rows===h)||(e.rows===4&&h===8&&e.width===64))
          e.width=w;e.words=w/2;e.rows=h
          if('height' in e)e.height=h
          n++
        }
      }
      // A variante já ampliada da textura de origem precisa conservar a largura esperada pelo
      // manifesto. A amostragem por vizinho mais próximo preserva as bordas do recorte.
      const old=stock('textures/'+name)
      let data=buf
      if((await sharp(old).metadata()).width===512 && w===64)data=await sharp(buf).resize(512,64,{kernel:"nearest"}).png().toBuffer()
      fs.mkdirSync(path.dirname(path.join(out,name)),{recursive:true})
      fs.writeFileSync(path.join(out,name),data)
      files.add(name)
    }
  }
  assert(n===240&&files.size===42)
  fs.writeFileSync(path.join(out,'manifest.json'),JSON.stringify(entries,null,1)+'\n')
  fs.writeFileSync(path.join(temp,'mod.json'),stock('mod.json'))
  fs.writeFileSync(path.join(b,'arquivos-verso.json'),JSON.stringify([...files],null,1))
  console.log(n+' registros ampliados em '+files.size+' recortes exclusivos do verso')
}
main().catch(err=>{console.error(err);process.exitCode=1})

