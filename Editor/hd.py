"""Biblioteca HD do criador. As operações de escrita usam TRAVA do servidor."""
import json
import os
import re
import shutil
import uuid
from datetime import datetime
from pathlib import Path

from PIL import Image
import comum
import montar

ROOT = Path(comum.AQUI) / 'Remasterizacao'
STATE = ROOT / 'progresso.json'


def gravar(arq, obj):
    arq.parent.mkdir(parents=True, exist_ok=True)
    tmp = arq.with_suffix('.tmp')
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=1), encoding='utf8')
    tmp.replace(arq)


def ler():
    if STATE.exists():
        return json.loads(STATE.read_text(encoding='utf-8-sig'))
    return dict(auto=True, lotes={}, itens={}, historico=[])


def evento(s, acao, alvo, **dados):
    s['historico'].insert(0, dict(data=datetime.now().isoformat(timespec='seconds'),
                                  acao=acao, alvo=alvo, **dados))


def copia(src, dst):
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_suffix('.tmp')
    shutil.copyfile(src, tmp)
    tmp.replace(dst)


def conferir(r, arquivo, reg):
    with Image.open(arquivo) as im:
        escala = im.width // reg['w']
        if im.format != 'PNG' or escala not in (4, 8, 16) or im.size != (reg['w']*escala, reg['h']*escala):
            raise ValueError('Escala ou formato inválido em ' + r)
        with Image.open(Path(comum.ORIGINAIS)/r) as orig:
            a = orig.convert('RGBA').getchannel('A').getextrema()
        b = im.convert('RGBA').getchannel('A').getextrema()
        if not b[1] or (a[0] == 0 and b[0] != 0) or (a[0] == 255 and b[0] < 255):
            raise ValueError('Confira a transparência de ' + r)
    return escala


def importar(c, lote):
    if not re.fullmatch(r'[0-9]{3,6}', lote):
        raise ValueError('Número de lote inválido')
    s = ler()
    if lote != '000' and not s['lotes'].get('000', {}).get('validado'):
        raise ValueError('Aprove o piloto primeiro.')
    dados = json.loads((ROOT/'lotes'/f'{lote}.json').read_text(encoding='utf-8-sig'))
    regs = c.registros()
    lista = dados['itens']
    if not lista or len(lista) != len(set(lista)) or not set(lista) <= regs.keys():
        raise ValueError('Confira a lista de imagens.')
    if lote in s['lotes'] and lista != s['lotes'][lote]['itens']:
        raise ValueError('Use outro número para um grupo diferente.')
    pasta = ROOT/'processadas'/lote
    for r in lista:
        src = pasta/r
        escala = conferir(r, src, regs[r])
        h = comum.hash_arquivo(str(src))
        d = s['itens'].setdefault(r, {})
        if d.get('hash') == h and d.get('lote') == lote:
            continue
        v = f'biblioteca/{lote}/{h}.png'
        copia(src, ROOT/v)
        d.setdefault('versoes', []).append(dict(arq=v, escala=escala, hash=h, lote=lote))
        d.update(lote=lote, hd=v, hash=h, escala=escala, status='Revisão')
    s['lotes'][lote] = dict(nome=dados['nome'], itens=lista, validado=False)
    evento(s, 'Importação', lote, total=len(lista))
    gravar(STATE, s)


def arquivo(s, r, tipo, index=-1):
    d = s['itens'].get(r, {})
    if tipo == 'versao':
        return ROOT/d['versoes'][index]['arq']
    return ROOT/d[tipo]


def montar_lote(c, nomes):
    camadas = set()
    for r in nomes:
        camadas.update(c.m.dono.get(os.path.normcase(c.caminho(r)), ()))
    c.m.por_codigo = montar.personagens_por_codigo(c.m.indice)
    for camada in sorted(camadas):
        c.m.refazer(camada)
    c.m.gravar()


def aplicar(c, s, alvos, acao, alvo):
    # Guarda a versão instalada antes da primeira escrita. Cada operação tem backup próprio.
    token = uuid.uuid4().hex
    pasta = ROOT/'backups'/token
    regs = c.registros()
    plano = {}
    for r, src in alvos.items():
        if r not in regs:
            raise ValueError('Imagem desconhecida')
        dst = Path(c.caminho(r))
        h = comum.hash_arquivo(str(src))
        d = s['itens'].setdefault(r, {})
        if src == Path(comum.ORIGINAIS)/r and h != regs[r]['hash']:
            raise ValueError('Original inválido em ' + r)
        if src == ROOT/d.get('aprovada','') and h != d['aprovada_hash']:
            raise ValueError('Versão HD corrompida em ' + r)
        if comum.hash_rapido(str(dst)) == h:
            continue
        copia(dst, pasta/r)
        plano[r] = src
    evento(s, acao, alvo, total=len(plano), backup=token if plano else None)
    if not plano:
        gravar(STATE, s)
        return 0
    gravar(pasta/'operacao.json', dict(acao=acao, alvo=alvo, itens=list(plano)))
    try:
        for r, src in plano.items():
            copia(src, Path(c.caminho(r)))
        montar_lote(c, plano)
        gravar(STATE, s)
    except Exception as erro:
        for r in plano:
            copia(pasta/r, Path(c.caminho(r)))
        montar_lote(c, plano)
        raise RuntimeError(f'Operação desfeita. Backup em {pasta}. {erro}') from erro
    return len(plano)


def manual(c, r, im):
    s = ler()
    v = 'manuais/' + uuid.uuid4().hex + '.png'
    (ROOT/v).parent.mkdir(parents=True, exist_ok=True)
    im.save(ROOT/v)
    d = s['itens'].setdefault(r, {})
    d.setdefault('manuais', []).append(v)
    d.update(manual=v, protegida=True, manual_hash=comum.hash_arquivo(str(ROOT/v)))
    aplicar(c, s, {r: ROOT/v}, 'Edição protegida', r)


def executar(c, p):
    s = ler()
    regs = c.registros()
    a, r, lote, cat = (p.get(k,'') for k in ('acao','rel','lote','categoria'))
    if a == 'importar':
        importar(c, lote)
        return dict(ok=True)
    alvo = r or lote or cat or 'Todas'
    if r:
        if r not in regs:
            raise ValueError('Imagem inválida')
        lista = [r]
    elif lote:
        lista = s['lotes'][lote]['itens']
    elif cat:
        lista = [x for x in regs if montar.aba_de(x)==cat]
    else:
        lista = list(regs)
    if not lista:
        raise ValueError('Seleção vazia')
    if a == 'validar':
        if not lote or r or cat:
            raise ValueError('Selecione um lote.')
        for x in lista:
            d = s['itens'][x]
            if d['lote'] != lote or d['status'] not in ('Revisão','Aprovada'):
                raise ValueError('Resolva as pendências do lote primeiro.')
            conferir(x, ROOT/d['hd'], regs[x])
            d.update(status='Aprovada', aprovada=d['hd'], aprovada_hash=d['hash'])
        s['lotes'][lote]['validado'] = True
        evento(s, 'Lote aprovado', lote)
        if not s['auto']:
            gravar(STATE, s)
            return dict(ok=True, msg='Lote aprovado. Instalação automática pausada.')
        a = 'instalar'
    if a == 'desfazer' and lote:
        for ev in s['historico']:
            if ev['acao']=='Instalação' and ev['alvo']==lote and ev.get('backup'):
                pasta = ROOT/'backups'/ev['backup']
                nomes = json.loads((pasta/'operacao.json').read_text(encoding='utf8'))['itens']
                alvos = {x:pasta/x for x in nomes if not s['itens'][x].get('protegida')}
                return dict(ok=True,total=aplicar(c,s,alvos,'Desfazer lote',lote))
        raise ValueError('Sem instalação anterior desse lote.')
    if a in ('instalar','original'):
        global_ = alvo=='Todas'
        if a=='instalar' and not global_ and not s['auto']:
            raise ValueError('Ative o modo HD primeiro.')
        if global_:
            s['auto'] = a=='instalar'
        alvos = {}
        for x in lista:
            d = s['itens'].get(x,{})
            if a=='original':
                if d.get('protegida') and not global_ and not r:
                    continue
                if comum.hash_rapido(c.caminho(x)) != regs[x]['hash']:
                    alvos[x] = Path(comum.ORIGINAIS)/x
            elif d.get('protegida'):
                alvos[x] = ROOT/d['manual']
            elif d.get('aprovada') and s['lotes'].get('000',{}).get('validado'):
                alvos[x] = ROOT/d['aprovada']
        n = aplicar(c,s,alvos,'Instalação' if a=='instalar' else 'Originais',alvo)
        return dict(ok=True,total=n,backup=str(ROOT/'backups'/s['historico'][0]['backup']) if n else '')
    if not r:
        raise ValueError('Selecione uma imagem.')
    d = s['itens'].setdefault(r,{})
    if a=='proteger' and d.get('manual'):
        d['protegida'] = not d.get('protegida')
    elif a=='refazer':
        d['status']='Refazer'
    elif a=='aprovar' and d.get('hd'):
        d['status']='Aprovada'
        if s['lotes'][d['lote']]['validado']:
            d.update(aprovada=d['hd'], aprovada_hash=d['hash'])
    elif a=='versao':
        v=d['versoes'][int(p['index'])]
        d.update(hd=v['arq'],hash=v['hash'],escala=v['escala'],status='Revisão')
    elif a=='recuperar':
        src=ROOT/d['manuais'][int(p['index'])]
        with Image.open(src) as im:
            manual(c,r,im)
        return dict(ok=True)
    else:
        raise ValueError('Ação indisponível.')
    evento(s,a,r)
    gravar(STATE,s)
    return dict(ok=True)

