// Painel do editor no modo criador.
let biblioteca, paginaHD='Visão geral', categoriaHD='', filtroHD='', loteHD='', termoHD='', limiteHD=36;
if (location.hash==='#piloto'){
  aba='HD';paginaHD='Galeria';loteHD='000';
}
const caixaHD=document.createElement('dialog');
caixaHD.id='compararHD';
document.body.append(caixaHD);
const escHD=s=>String(s).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('"','&quot;');
// rel é a chave compartilhada com os registros de hd.py. Os nomes curtos da galeria
// podem se repetir entre pastas e não identificam uma versão.
const regHD=i=>biblioteca.itens[i.rel]||{};
const urlHD=(i,t='hd',n=0)=>'/hd.png?rel='+encodeURIComponent(i.rel)+'&tipo='+t+'&index='+n;
const btnHD=(texto,acao,prim=false)=>`<button class="b ${prim?'prim':''}" data-hd="${acao}">${escHD(texto)}</button>`;
const opHD=(lista,selecionado)=>lista.map(x=>`<option ${x===selecionado?'selected':''}>${escHD(x)}</option>`).join('');
async function hdAtualizar(){
  biblioteca=await (await fetch('/api/hd')).json();
}
function hdAba(nav){
  const b=document.createElement('button');
  b.textContent='Remasterização HD';
  b.className=aba==='HD'?'ativa':'hgold';
  b.onclick=()=>{aba='HD';desenharAbas();desenharLista()};
  nav.append(b);
}
function hdSelo(i){
  const d=regHD(i);
  const txt=d.protegida?'Manual protegida':d.status==='Refazer'?'Refazer':i.instalada?'HD instalada':d.status||(i.editada?'Editada':'');
  return txt?`<span class="selo ed">${escHD(txt)}</span>`:'';
}
// A página é recomposta a partir dos itens do editor e do histórico de revisão.
// Conserve fora do HTML os filtros que devem sobreviver à atualização do painel.
function hdDesenhar(){
  const s=biblioteca;
  const abas=['Visão geral','Lotes','Galeria','Pendências','Histórico'];
  const grupos=Object.keys(s.lotes).sort().reverse();
  const cats=[...new Set(itens.map(i=>i.aba))].sort();
  const num=f=>itens.filter(f).length;
  const arte=i=>!regHD(i).tecnico;
  const alvo=num(arte), tecnicas=itens.length-alvo;
  const aprovadas=num(i=>arte(i)&&regHD(i).aprovada), instaladas=num(i=>arte(i)&&i.instalada);
  const artistica=i=>{
    const d=regHD(i);
    return arte(i) && d.status==='Aprovada' && !!d.aprovada && (Number(d.lote)<6 || s.lotes[d.lote]?.nome?.startsWith('IA ·'));
  };
  const totalArte=num(artistica);
  const contadores=[['Inventário',itens.length],['Padrão do piloto',totalArte],['Ampliações provisórias',aprovadas-totalArte],['HD instaladas',instaladas],['Para revisar',num(i=>['Revisão','Refazer'].includes(regHD(i).status))],['Manuais protegidas',num(i=>regHD(i).protegida)]];
  const lotes=grupos.map(l=>{
    const g=s.lotes[l], atuais=g.itens.filter(x=>s.itens[x]?.lote===l && !s.itens[x].tecnico);
    if(!atuais.length && g.itens.length) return `<div class="hbox hrow"><div class="grow"><small>LOTE ${l} · HISTÓRICO</small><h3>${escHD(g.nome)}</h3>Substituído por lotes mais recentes. Versões anteriores disponíveis na galeria.</div></div>`;
    const n=atuais.filter(x=>s.itens[x].status==='Aprovada').length;
    return `<div class="hbox hrow"><div class="grow"><small>LOTE ${l} · ${g.itens.length} TEXTURAS</small>
    <h3>${escHD(g.nome)}</h3>${g.validado?'Validado':n+' aprovadas individualmente · aguardando validação do lote'}</div>
    ${btnHD('Comparar','ver:'+l,true)}${g.validado?btnHD('Reinstalar','instalar:'+l):btnHD('Aprovar lote','validar:'+l)}
    ${g.validado && atuais.length===g.itens.length?btnHD('Desfazer instalação','desfazer:'+l):''}</div>`
  });
  let corpo='';
  if(paginaHD==='Visão geral'){
    corpo=`<div class="hnums">${contadores.map(([label,n])=>`<div class="hbox"><small>${label}</small><b>${n.toLocaleString('pt-BR')}</b></div>`).join('')}</div>
    <div class="hbox">${[['Acabamento artístico do piloto',totalArte],['Instalação HD',instaladas]].map(([l,n])=>`<div class="hrow"><span class="grow">${l} · ${n} de ${alvo} artes</span>${(100*n/Math.max(1,alvo)).toFixed(2)}%<progress value="${n}" max="${Math.max(1,alvo)}"></progress></div>`).join('')}
    ${tecnicas?`<p>O inventário também inclui ${num(i=>regHD(i).tecnico?.tipo==='Miniatura duplicada')} cópias das miniaturas e ${num(i=>regHD(i).tecnico?.tipo==='Texto do jogo')} nomes de cartas que o jogo desenha. Esses registros técnicos ficam fora da contagem de artes e podem ser consultados na galeria.</p>`:''}</div>
    ${lotes[0]||''}<h3>Por categoria</h3>${cats.map((cat,k)=>{
      const rows=itens.filter(i=>i.aba===cat);
      return `<div class="hrow log"><div class="grow">${cat} · ${rows.filter(artistica).length} de ${rows.filter(arte).length} artes no padrão do piloto</div>
      ${btnHD('Ver','cat:'+k)}${btnHD('Instalar HD','instalar::'+k)}${btnHD('Restaurar','original::'+k)}</div>`
    }).join('')}`;
  }else if(paginaHD==='Lotes') corpo=lotes.join('')||'Sem lotes importados.';
  else if(paginaHD==='Histórico') corpo=s.historico.map(h=>`<div class="log"><small>${h.data.replace('T',' ')}</small><b>${escHD(h.acao)}</b> · ${escHD(h.alvo)} ${h.total!=null?' · '+h.total+' alterações':''} ${h.backup?'<small>backups/'+h.backup+'</small>':''}</div>`).join('');
  else corpo=`<div class="hrow"><input id="hbusca" type="search" placeholder="Pesquisar textura" value="${escHD(termoHD)}">
    <select id="hcat"><option value="">Todas as categorias</option>${opHD(cats,categoriaHD)}</select>
    <select id="hlote"><option value="">Todos os lotes</option>${grupos.map(l=>`<option value="${l}" ${l===loteHD?'selected':''}>Lote ${l}</option>`).join('')}</select>
    <select id="hfiltro"><option value="">Todas as situações</option>${opHD(['Pendente','Revisão','Refazer','Aprovada','Instalada','Protegida','Miniatura duplicada','Texto do jogo'],filtroHD)}</select><small id="hconta"></small></div>
    <div class="hgrid" id="hgrid"></div><div class="hrow" id="hmais"></div>`;
  $('conteudo').innerHTML=`<div id="central">
    <div class="hrow"><div class="grow"><h2>Remasterização HD</h2><p>${s.auto?'Instalação automática após validar cada lote':'Modo Original · instalação automática pausada'} · IA generativa com referência no piloto</p></div>
    ${btnHD('Atualizar','atualizar')}${btnHD('Exportar relatório','exportar')}${btnHD(s.auto?'Instalar todas em HD':'Ativar modo HD','instalar',true)}</div>
    <div class="hrow">${abas.map((x,k)=>btnHD(x,'tab:'+k,x===paginaHD)).join('')}</div>${corpo}</div>`;
  if($('hgrid')){
    const filtrar=()=>{limiteHD=36;termoHD=$('hbusca').value;categoriaHD=$('hcat').value;loteHD=$('hlote').value;filtroHD=$('hfiltro').value;galeriaHD()};
    for(const id of ['hbusca','hcat','hlote','hfiltro']) $(id).oninput=filtrar;
    galeriaHD();
  }
  // Delegue os cliques ao contêiner porque os botões da grade são recriados ao filtrar.
  $('central').onclick=async e=>{
    const codigo=e.target.closest('[data-hd]')?.dataset.hd;
    if(!codigo)return;
    const [a,l,k]=codigo.split(':');
    if(a==='atualizar')return carregar();
    if(a==='exportar'){
      const link=document.createElement('a');
      link.href=URL.createObjectURL(new Blob([JSON.stringify({...s,inventario:itens},null,2)],{type:'application/json'}));
      link.download='relatorio-hd.json';link.click();setTimeout(()=>URL.revokeObjectURL(link.href),2000);return;
    }
    if(a==='mais'){limiteHD+=36;return galeriaHD()}
    if(a==='abrir')return compararHD(itens[l]);
    if(['ver','tab','cat'].includes(a)){
      categoriaHD=a==='cat'?cats[l]:'';loteHD=a==='ver'?l:'';termoHD=filtroHD='';
      paginaHD=a==='tab'?abas[l]:'Galeria';limiteHD=36;return hdDesenhar();
    }
    await acaoHD({acao:a,lote:l,categoria:cats[k]},e.target.textContent);
  };
}
// O limite vale para a renderização. Conte os resultados de todos os filtros antes de
// recortar a página para que o botão de expansão não esconda itens.
function galeriaHD(){
  const ordem=biblioteca.lotes[loteHD]?.itens;
  const rows=itens.filter(i=>{
    const d=regHD(i);
    return (!categoriaHD||i.aba===categoriaHD)&&(!ordem||ordem.includes(i.rel))&&
      (paginaHD!=='Pendências'||['Revisão','Refazer'].includes(d.status))&&
      (!filtroHD||(d.status||'Pendente')===filtroHD||(filtroHD==='Instalada'&&i.instalada)||(filtroHD==='Protegida'&&d.protegida))&&
      i.rel.toLowerCase().includes(termoHD.toLowerCase());
  });
  if(ordem)rows.sort((a,b)=>ordem.indexOf(a.rel)-ordem.indexOf(b.rel));
  $('hconta').textContent=rows.length+' texturas';
  $('hgrid').innerHTML=rows.slice(0,limiteHD).map(i=>{
    const d=regHD(i);
    return `<button class="item" data-hd="abrir:${itens.indexOf(i)}"><div class="mini"><img loading="lazy" src="${d.hd?urlHD(i):urlImg(i.rel,'original')}" alt=""></div>
    <div class="info"><div class="nome" title="${escHD(i.rel)}">${escHD(nomeCurto(i.rel))}</div>
    <small>${i.aba} · ${d.escala?d.escala+'×':'1×'}</small> ${hdSelo(i)}</div></button>`
  }).join('')||'<p>Nenhuma textura nesta seleção.</p>';
  $('hmais').innerHTML=rows.length>limiteHD?btnHD('Mostrar mais','mais'):'';
}
// O servidor pode remontar várias camadas no mesmo pedido. Bloqueie novos cliques até a
// resposta e recarregue o estado persistido antes de mostrar o próximo resultado.
async function acaoHD(p,label){
  const alvo=p.rel||p.categoria||(p.lote?'lote '+p.lote:'todas as texturas');
  if(!confirm(label+' — '+alvo+'?'+(p.acao==='validar'&&biblioteca.auto?' O lote será instalado agora.':'')+(p.acao==='instalar'?' Edições protegidas têm prioridade.':'')))return;
  caixaHD.close();document.body.inert=true;
  try{
    const resp=await fetch('/api/hd',{method:'POST',headers:{'X-Editor':'hd','Content-Type':'application/json'},body:JSON.stringify(p)});
    const j=await resp.json();
    if(!j.ok)throw Error(j.msg);
    await carregar();
    if(j.msg||j.total!=null)alert(j.msg||'Texturas alteradas: '+j.total);
  }catch(err){alert(err.message)}finally{document.body.inert=false}
}
function compararHD(i){
  const d=regHD(i),o=urlImg(i.rel,'original'),h=d.hd?urlHD(i):o;
  caixaHD.innerHTML=`<div class="cab"><b>${escHD(i.rel)}</b><button class="x" aria-label="Fechar">×</button></div><div class="corpo">
    <div class="hcols">${[['Original',o,i.w,i.h],[d.hd?'HD · '+d.escala+'×':'Sem versão HD',h,i.w*d.escala,i.h*d.escala],['Instalada',urlImg(i.rel,'atual'),i.atual_w,i.atual_h]].map(([l,url,w,t],k)=>`<div>${l} <small>${w?w+' × '+t:''}</small><div class="hstage"><img class="${k?'':'pixel'}" src="${url}"></div></div>`).join('')}</div>
    <div class="hrow"><label>Zoom <input type="range" id="hzoom" min="1" max="6" value="1" step=".1"></label>
    ${d.hd?'<label>Original ↔ HD <input type="range" id="hcorte" value="50"></label>':''} <small>Mova o cursor para explorar.</small></div>
    ${d.hd?`<div class="hstage wide"><img class="pixel" src="${o}"><div class="mask"><img src="${h}"></div></div>`:''}
    <div class="hrow">${d.hd?btnHD('Aprovar imagem','aprovar',true):''}${btnHD('Solicitar revisão','refazer')}
    ${d.aprovada?btnHD('Instalar HD','instalar'):''}${btnHD('Restaurar original','original')}
    ${d.manual?btnHD(d.protegida?'Remover proteção':'Proteger edição','proteger'):''}</div>
    <div class="hrow">${(d.versoes||[]).map((v,k)=>btnHD('Revisar versão '+(k+1),'versao:'+k)).join('')}
    ${(d.manuais||[]).map((v,k)=>btnHD('Recuperar manual '+(k+1),'recuperar:'+k)).join('')}</div></div>`;
  caixaHD.querySelector('.x').onclick=()=>caixaHD.close();
  caixaHD.style.setProperty('--zoom','1');caixaHD.style.setProperty('--corte','50%');
  // Os controles escrevem as variáveis lidas por .hstage em hd.css. Zoom e corte afetam
  // apenas a comparação visual, sem alterar as versões arquivadas.
  $('hzoom').oninput=e=>caixaHD.style.setProperty('--zoom',e.target.value);
  if($('hcorte'))$('hcorte').oninput=e=>caixaHD.style.setProperty('--corte',e.target.value+'%');
  for(const el of caixaHD.querySelectorAll('.hstage'))el.onpointermove=e=>{
    const b=el.getBoundingClientRect();
    caixaHD.style.setProperty('--foco',((e.clientX-b.left)/b.width*100)+'% '+((e.clientY-b.top)/b.height*100)+'%');
  };
  caixaHD.onclick=e=>{
    if(e.target.dataset.hd){
      const [acao,index]=e.target.dataset.hd.split(':');
      acaoHD({acao,rel:i.rel,index},e.target.textContent);
    }
  };
  caixaHD.showModal();
}

