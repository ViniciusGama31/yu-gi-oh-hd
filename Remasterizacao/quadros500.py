"""Composição das camadas independentes de olhos e boca do banco WA."""
from pathlib import Path
from collections import defaultdict
import os
import numpy as np
from PIL import Image

def combinar(pasta,linhas,imagens,querem):
    grupos=defaultdict(dict)
    for linha in linhas:
        if not linha or linha.startswith('#'):
            continue
        linha=linha.split(maxsplit=9)
        grupos[tuple(linha[:2])].setdefault(linha[4],[]).append(linha)
    for grupo in grupos.values():
        if not all(t in grupo for t in 'PBF'):
            continue
        p=grupo['P'][0]
        def arquivo(e):
            return Path(pasta).joinpath(*e[9].split('/')[2:])
        def abrir(e):
            with Image.open(arquivo(e)) as im:
                return np.array(im.convert('RGBA'))
        base=abrir(p)
        for b in grupo['B']:
            piscar=abrir(b)
            if base.shape!=piscar.shape or p[5:9]!=b[5:9]:
                continue
            olhos=np.any(piscar!=base,axis=2)
            for f in grupo['F']:
                fala=abrir(f)
                if base.shape!=fala.shape or p[5:9]!=f[5:9]:
                    continue
                # Uma edição que muda o mesmo local nas duas imagens
                # mantém a prioridade da fala. Não se mistura a arte.
                if np.any(olhos & np.any(fala!=base,axis=2) & np.any(piscar!=fala,axis=2)):
                    continue
                dentro='simultaneas/'+ '_'.join([p[0],p[1],b[2],f[3]])+'.png'
                destino=Path(pasta)/dentro
                destino.parent.mkdir(exist_ok=True)
                novo=p[:2]+[b[2],f[3],'C']+p[5:9]+['textures/personagens_inteiros/'+dentro]
                fala[olhos]=piscar[olhos]
                if not destino.exists() or not np.array_equal(fala,abrir(novo)):
                    Image.fromarray(fala).save(destino,compress_level=2)
                linhas.append(' '.join(novo))
                querem.add(os.path.normcase(str(destino)))
                imagens.append(dentro)

if __name__=='__main__':
    from cobertura import *
    import shutil
    b=root/'build-500'
    pasta=b/sys.argv[1]/'yu-gi-oh-hd/textures/personagens_inteiros'
    for x in ['personagens/processadas','heishin','heishin/complementos']:
        for arq in (b/x/'montadas/personagens').glob('*/*.png'):
            dst=pasta/arq.parent.name/arq.name
            assert dst.exists()
            shutil.copyfile(arq,dst)
    indice=pasta/'personagens.txt'
    linhas=Path('textures/personagens_inteiros/personagens.txt').read_text(encoding='utf-8-sig').splitlines()
    linhas=[l for l in linhas if ' C ' not in l]
    imagens=[]
    combinar(pasta,linhas,imagens,set())
    indice.write_text('\n'.join(linhas)+'\n',encoding='utf8')
    print(len(imagens), 'combinações adicionais')
    assert len(imagens)==228
