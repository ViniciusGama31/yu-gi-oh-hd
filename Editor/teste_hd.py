"""Teste integrado sem alterações no jogo nem na biblioteca ativa."""
import shutil
import tempfile
from pathlib import Path
from unittest.mock import patch
import servidor as s

# Este teste usa o acervo de um criador, inclusive o piloto com quinze imagens. A pasta
# provisória recebe os destinos de escrita. Execute em processo separado, sem o vigia.
def testar(base):
    h,m,c=s.hd,s.montar,s.comum
    copia=base/'Remasterizacao'
    for nome in ['processadas','lotes']:
        shutil.copytree(h.ROOT/nome,copia/nome)
    h.ROOT=copia
    h.STATE=copia/'progresso.json'
    shutil.copytree(c.INTEIRAS,base/'inteiras')
    shutil.copy2(c.CACHE,base/'.hashes.json')
    c.CACHE=str(base/'.hashes.json')
    c.AQUI=str(base)
    c.INTEIRAS=str(base/'inteiras')
    tx=base/'textures'
    tx.mkdir()
    c.TEXTURAS=str(tx)
    c.COPIA_DO_JOGO=str(base/'sem_jogo'/'mod')
    m.MANIFEST=str(tx/'manifest.json')
    m.EDITOR_DADOS=str(tx/'_editor')
    m.PERSONAGENS_TXT=str(tx/m.PASTA_PERS/'personagens.txt')
    m.PECAS_TXT=str(tx/m.PASTA_PECAS/'pecas.txt')
    editor=s.Criador()
    h.importar(editor,'000')
    def op(acao,**kw):
        return h.executar(editor,dict(acao=acao,**kw))
    # Importar disponibiliza as versões para revisão. Só validar autoriza a primeira instalação.
    assert op('instalar')['total']==0
    assert op('validar',lote='000')['total']==15
    assert sum(i['instalada'] for i in editor.lista())==15
    assert Path(m.PECAS_TXT).exists() and Path(m.PERSONAGENS_TXT).exists()
    assert op('desfazer',lote='000')['total']==15
    assert op('instalar',lote='000')['total']==15
    r=h.ler()['lotes']['000']['itens'][0]
    im=s.Image.new('RGBA',(102,96),'red')
    h.manual(editor,r,im)
    # A restauração global pausa as instalações, mantendo o histórico da edição manual para
    # quando o usuário reativar o modo HD.
    assert op('original')['total']==15 and not h.ler()['auto']
    assert op('validar',lote='000')['ok'] and not h.ler()['auto']
    assert op('instalar')['total']==15
    assert s.Image.open(editor.caminho(r)).getpixel((5,5))[0]==255
    assert op('original')['total']==15
    gravar=editor.m.gravar
    # A primeira gravação falha de propósito. A chamada seguinte pertence à recuperação das
    # fontes originais. Confira o estado persistido depois de reconstruir o pacote.
    with patch.object(editor.m,'gravar',side_effect=[OSError('simulação'),None]):
        try:
            op('instalar')
        except RuntimeError as err:
            assert 'desfeita' in str(err)
        else:
            raise AssertionError('Falha simulada não detectada')
    gravar()
    assert not h.ler()['auto']
    assert sum(i['editada'] for i in editor.lista())==0
    print('OK - piloto, instalação, restauração, proteção manual, pausa, recuperação')

if __name__=='__main__':
    with tempfile.TemporaryDirectory(dir=s.EDITOR) as pasta:
        testar(Path(pasta))
