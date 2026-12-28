"""Gera inventários locais para as ferramentas da revisão 502, sem copiar imagens."""
from pathlib import Path
import argparse
import hashlib
import json
import zipfile

ROOT = Path(__file__).resolve().parent
PREFIX = "yu-gi-oh-hd/"


def digest(stream):
    return hashlib.file_digest(stream, "sha256").hexdigest()


# Criação exclusiva evita misturar hashes de revisões distintas. Se a base mudar, conserve o
# inventário correspondente antes de preparar outro conjunto de entradas.
def write_new(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as f:
        json.dump(content, f, ensure_ascii=False, indent=1)
        f.write("\n")


# verso502.cjs usa as chaves relativas com barras normais para conferir o arquivo de origem
# antes de projetar os recortes. Ignore referências que saiam do diretório selecionado.
def inventory(folder):
    if not (folder / "textures/manifest.json").is_file():
        raise ValueError("Selecione a pasta do mod que contém textures/manifest.json")
    records = {}
    for p in sorted(folder.rglob("*")):
        if p.is_file() and p.resolve().is_relative_to(folder):
            with p.open("rb") as f:
                records[p.relative_to(folder).as_posix()] = digest(f)
    write_new(ROOT / "build-502/original.json", {"hashes": records})


def package(name):
    if Path(name).name != name or not name.lower().endswith(".zip"):
        raise ValueError("Informe apenas o nome do ZIP em _pacote")
    path = ROOT.parent / "_pacote" / name
    outputs = [ROOT / "Revisao-502/Pacote.json", ROOT / "build-502/revisao.json"]
    if any(p.exists() for p in outputs):
        raise FileExistsError("Já há um inventário local da revisão 502")
    # Separe a identidade do ZIP completo da identidade dos arquivos instaláveis. A conversão
    # Android troca o empacotamento, mas ainda precisa provar de qual pacote vieram os recursos.
    with path.open("rb") as f:
        meta = {"nome": name, "bytes": path.stat().st_size, "sha256": digest(f)}
    records = {}
    with zipfile.ZipFile(path) as z:
        # Só o conteúdo sob o prefixo do mod entra na conversão. Rejeite caminhos ambíguos antes de
        # usá-los como chaves para que um segundo registro não substitua o primeiro.
        for item in z.infolist():
            if item.is_dir() or not item.filename.startswith(PREFIX):
                continue
            rel = item.filename[len(PREFIX):]
            if not rel or "\\" in rel or ":" in rel or set(rel.split("/")) & {"", ".", ".."} or rel in records:
                raise ValueError("Entrada inválida ou duplicada")
            with z.open(item) as f:
                records[rel] = digest(f)
    required = {"mod.json", "LEIA-ME.txt", "yu-gi-oh-hd.aarch64-translated.o", "textures/manifest.json"}
    if not required.issubset(records):
        raise ValueError("O ZIP não contém o pacote completo da revisão 502")
    write_new(outputs[0], meta)
    write_new(outputs[1], records)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--base", type=Path, help="Pasta de origem para verso502.cjs")
    source.add_argument("--pacote", help="Nome do ZIP completo em _pacote para android502.py")
    args = parser.parse_args()
    if args.base:
        inventory(args.base.resolve(strict=True))
    else:
        package(args.pacote)
