"""Compila a parte nativa do Yu-Gi-Oh HD com o SDK distribuído com o jogo."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile

ROOT = Path(__file__).resolve().parent
WORK = ROOT / "build"
MOD = "yu-gi-oh-hd"
# Cada alvo informa o nome aceito pelo SDK, a classe ELF, o identificador de arquitetura e o
# sufixo que o carregador do jogo procura. A classe 1 representa 32 bits e a 2 representa 64.
TARGETS = {
    "Windows": [("i386", 1, 3, ".o"), ("x86_64-windows", 2, 62, ".x86_64-windows.o")],
    "Android": [("aarch64-translated", 2, 183, ".aarch64-translated.o")],
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sdk", type=Path, required=True, help="Pasta sdk com include e tools")
    parser.add_argument("--cc", type=Path, help="Caminho do clang do LLVM-MinGW")
    parser.add_argument("--platform", choices=TARGETS)
    args = parser.parse_args()
    sdk = args.sdk.resolve(strict=True)
    if not (sdk / "tools/build_mod.py").is_file() or not (sdk / "include").is_dir():
        parser.error("Informe a pasta sdk fornecida com a distribuição do jogo")
    if args.cc:
        os.environ["MEMORIES_MOD_CC"] = str(args.cc.resolve(strict=True))
    # Importe o compilador da distribuição indicada sem gravar bytecode no SDK. As pastas de
    # trabalho e de cache pertencem ao projeto do mod, inclusive quando o SDK está em outro disco.
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(sdk / "tools"))
    import build_mod
    if not build_mod.SHIPPED or Path(build_mod.SDK).resolve() != sdk:
        parser.error("SDK incompatível")
    WORK.mkdir(exist_ok=True)
    build_mod.ROOT = str(ROOT)
    build_mod.CACHE = str(WORK / "mod-build")
    tempfile.tempdir = str(WORK)
    # A compilação usa a descrição da revisão publicada. O editor pode atualizar o manifesto da
    # raiz durante a montagem das texturas e isso não deve alterar os objetos deste build.
    manifest = ROOT / "release/mod.json"
    desc = json.loads(manifest.read_text(encoding="utf-8-sig"))
    if desc.get("id") != MOD or desc.get("library") != MOD:
        raise ValueError("Confira o identificador do mod no manifesto")
    with tempfile.TemporaryDirectory(dir=WORK) as tmp:
        src = Path(tmp) / MOD
        src.mkdir()
        for f in (manifest, ROOT / "abertura.c", ROOT / "personagens_hd.c", ROOT / "pl_mpeg.h"):
            shutil.copyfile(f, src / f.name)
        for platform in ([args.platform] if args.platform else TARGETS):
            out = WORK / platform / MOD
            out.mkdir(parents=True, exist_ok=True)
            for target, bits, machine, suffix in TARGETS[platform]:
                # A lista de exportações é específica do alvo. Interrompa a compilação se o SDK não puder
                # validar as funções necessárias ao objeto que será entregue.
                if build_mod.provided(build_mod.SDK, target) is None:
                    raise RuntimeError(f"O SDK não tem a lista de exportações para {target}")
                obj = build_mod.build(str(src), str(out), games=[build_mod.SDK], target=target, build_tool=False)
                if not obj or Path(obj).resolve() != (out / (MOD + suffix)).resolve():
                    raise RuntimeError(f"Falha ao gerar o objeto para {target}")
                # Confirme um objeto ELF relocável little-endian antes de confiar no nome do arquivo.
                # Nos alvos de 64 bits também se exige a identificação da ABI esperada pelo port.
                data = Path(obj).read_bytes()
                if data[:6] != b"\x7fELF" + bytes([bits, 1]) or data[16:20] != bytes([1, 0, machine, 0]):
                    raise RuntimeError(f"Objeto inválido para {target}")
                if bits == 2 and (b".memories.abi\0" not in data or target.encode() + b"\0" not in data):
                    raise RuntimeError(f"Identificação de plataforma ausente para {target}")
                print(Path(obj).relative_to(ROOT), sha256(data).hexdigest())
            for f in (manifest, ROOT / "LICENSE", ROOT / "LICENSE-Re-Decomp.txt", ROOT / "pl_mpeg.h"):
                shutil.copyfile(f, out / f.name)
    print("Código pronto. Use as texturas locais correspondentes à revisão do manifesto.")


if __name__ == "__main__":
    main()
