"""Pacote instalável da revisão 502. Mantém todos os recursos do jogo, sem as matrizes de arquivo."""
import hashlib, json, os, struct, zipfile
from pathlib import Path
here = Path(__file__).resolve().parent
audit = here / 'Android-502'
work = here / 'build-android-502'
packages = here.parent / '_pacote'
def read(p): return json.loads(p.read_text(encoding='utf-8-sig'))
# O inventário registra a identidade do ZIP completo e o hash de cada arquivo do mod. Estas
# leituras acontecem na importação e dependem de inventario502.py --pacote.
meta = read(here / 'Revisao-502/Pacote.json')
source = packages / meta['nome']
target = packages / 'Yu-Gi-Oh-HD-Rev502-Android-arm64.zip'
hashes = read(here / 'build-502/revisao.json')
overrides = here / 'Revisao-502/Manuais.json'
manual = read(overrides) if overrides.is_file() else {}
prefix = 'yu-gi-oh-hd/'
def check(ok,msg):
    if not ok: raise ValueError(msg)
def sha(content): return hashlib.sha256(content).hexdigest()
def filehash(f):
    with f.open('rb') as stream: return hashlib.file_digest(stream,'sha256').hexdigest()
# Confira o diretório central bruto do ZIP. Um deslocamento preenchido com 0xff indica que
# seria preciso ler o campo adicional ZIP64 para encontrar os dados.
def info(p):
    with zipfile.ZipFile(p) as z, p.open('rb') as data:
        data.seek(z.start_dir)
        count=0
        for item in z.infolist():
            h=data.read(46)
            check(h[:4]==b'PK\x01\x02', 'Diretório inválido')
            count+=int(h[42:46]==b'\xff'*4)
            data.seek(sum(struct.unpack_from('<HHH',h,28)),1)
        return dict(nome=p.name,bytes=p.stat().st_size,arquivos=len(z.infolist()),
                    descompactado=sum(q.file_size for q in z.infolist()),offsets_zip64=count,
                    metodos=sorted(set(q.compress_type for q in z.infolist())))
# O arquivo de instalação é específico da plataforma. Os demais arquivos devem conservar os
# mesmos bytes, mesmo que o método de compactação mude ao converter o pacote.
def verify(z):
    expected={prefix+k:v for k,v in hashes.items() if k!='LEIA-ME.txt'}
    expected[prefix+'LEIA-ME.txt']=sha((audit/'Instalacao.txt').read_bytes())
    check(set(z.namelist())==set(expected) and len(z.infolist())==len(expected), 'Lista diferente')
    check(len({n.casefold() for n in expected})==len(expected),'Duplicata')
    for f in z.infolist():
        check(f.extract_version<45 and f.compress_type in (0,8) and not(f.flag_bits&1) and not f.extra,f.filename)
        check(sha(z.read(f))==expected[f.filename],f.filename)
    for k,v in manual.items():check(sha(z.read(prefix+k))==v,k)
    desc=json.loads(z.read(prefix+'mod.json').decode('utf-8-sig'))
    check(desc['id']=='yu-gi-oh-hd' and prefix+desc['library']+'.aarch64-translated.o' in expected,'Android')
    # A lista de nomes e hashes não detecta um manifesto que aponta para um arquivo ausente.
    # Verifique também os caminhos que o port e os dois leitores de índices abrem em execução.
    textures=json.loads(z.read(prefix+'textures/manifest.json').decode('utf-8-sig'))
    check(all(prefix+'textures/'+e['file'] in expected for e in textures),'Referências no manifesto')
    for i in ('personagens_inteiros/personagens','pecas_inteiras/pecas'):
        txt=z.read(prefix+'textures/'+i+'.txt').decode('utf-8-sig')
        for line in txt.splitlines():
            if line.strip() and not line.startswith('#'):check(prefix+line.split()[-1] in expected,line)
    return expected
# Trabalhe em um arquivo parcial e só publique o nome de instalação depois de reabrir o ZIP
# e validar seu conteúdo e os limites do formato usado no Android.
def pack():
    work.mkdir(parents=True,exist_ok=True)
    tmp=work/(target.name+'.partial')
    check(not target.exists() and not tmp.exists(),'O pacote já existe.')
    stats=info(source)
    print('Entrada',stats,flush=True)
    check(source.stat().st_size==meta['bytes'] and filehash(source)==meta['sha256'],'Verifique o ZIP de origem')
    with zipfile.ZipFile(source) as z,zipfile.ZipFile(tmp,'x',allowZip64=False) as out:
        for k in sorted(hashes,key=lambda k:(k!='mod.json',k)):
            name=prefix+k
            data=z.read(name)
            check(sha(data)==hashes[k],k)
            if k=='LEIA-ME.txt': data=(audit/'Instalacao.txt').read_bytes()
            # Os PNGs já contêm dados comprimidos. Armazená-los diretamente evita recompressão e permite
            # usar DEFLATE só nos demais arquivos.
            out.writestr(name,data,compress_type=zipfile.ZIP_STORED if name.endswith('.png') else zipfile.ZIP_DEFLATED)
    print('Verificando ZIP final',flush=True)
    with zipfile.ZipFile(tmp) as z:expected=verify(z)
    new=info(tmp)
    check(new['offsets_zip64']==0 and new['bytes']<2**31 and new['descompactado']<2**31,'Limite')
    tmp.rename(target)
    new.update(nome=target.name,sha256=filehash(target),pngs=sum(k.endswith('.png')for k in expected),manuais=len(manual))
    (work/'esperados.json').write_text(json.dumps(expected,indent=1),encoding='utf8')
    (audit/'Pacote.json').write_text(json.dumps({'original':stats,'instalavel':new},indent=2),encoding='utf8')
    print('Saída',new,flush=True)
if __name__=='__main__':pack()

