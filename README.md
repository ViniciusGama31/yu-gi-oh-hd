# Yu-Gi-Oh HD · Revisão 502

Código do mod e ferramentas para editar texturas de **Yu-Gi-Oh! Forbidden Memories Recompiled**, edição americana SLUS-01411. A base do mod e o manifesto original são de **PauloH-Gudang**. A revisão 502 e a organização deste repositório são mantidas por [ViniciusGama31](https://github.com/ViniciusGama31).

Este repositório contém o código. As imagens remasterizadas, as matrizes de edição, o disco do jogo e os pacotes pessoais permanecem locais. **Para ver o visual HD no jogo, você precisa de um conjunto de texturas compatível.** Compilar os objetos gera apenas a parte executável do mod.

Para alterar o código, consulte o [guia de desenvolvimento](docs/DESENVOLVIMENTO.md). Ele apresenta os módulos, os formatos de dados e os testes de manutenção.

## Plataformas

| Sistema | Arquivos gerados em `build/` |
| --- | --- |
| Windows 32 e 64 bits | `Windows/yu-gi-oh-hd/yu-gi-oh-hd.o` e `yu-gi-oh-hd.x86_64-windows.o` |
| Android ARM64 com memória traduzida | `Android/yu-gi-oh-hd/yu-gi-oh-hd.aarch64-translated.o` |

## Compilação independente

Use Python 3.11 ou mais recente, o SDK da distribuição v0.3.1-preview.4 e LLVM-MinGW compatível com o SDK. A compilação dos três alvos foi verificada com Clang 23. Para o Android, o SDK precisa incluir o tradutor de LLVM e os arquivos de descrição do alvo. O script verifica a arquitetura de cada objeto. A execução desses novos objetos em jogo permanece pendente.

Na raiz do projeto, ajuste os caminhos no PowerShell.

```powershell
python -B compilar.py --sdk 'D:\YFM\sdk' --cc 'D:\LLVM-MinGW\bin\clang.exe'
```

Use `--platform Windows` ou `--platform Android` para compilar apenas uma plataforma. O script coloca uma cópia de [release/mod.json](release/mod.json) e os avisos de licença junto dos objetos. A cópia de trabalho [mod.json](mod.json) pertence ao editor. A compilação mantém as duas separadas.

## Instalação com recursos locais

1. Prepare a pasta `yu-gi-oh-hd` da plataforma com os objetos, o manifesto e a pasta `textures` correspondente. Confira `textures/manifest.json` e os arquivos referenciados. Faça backup das suas edições antes de substituir um pacote existente.
2. No Windows, copie a pasta para `mods` da instalação. No Android, importe pelo menu **Game → Mods → Import mod** o ZIP instalável com `yu-gi-oh-hd/mod.json` na primeira pasta. Mantenha as matrizes de edição fora desse ZIP.
3. Ative **Yu-Gi-Oh HD** e reinicie o jogo. Na revisão 502, a opção **ATK e defesa em HD** depende dos recursos correspondentes às molduras.

## Ferramentas de edição

O fluxo de criação usa Python, NumPy e Pillow. Para ler o catálogo e o disco locais, informe os caminhos da árvore de fontes do port e do arquivo BIN que você possui.

```powershell
$env:YFM_SOURCE = 'D:\YFM\codigo'
$env:YFM_USA_BIN = 'D:\YFM\disco\Yu-Gi-Oh! Forbidden Memories (USA).bin'
python -m pip install numpy pillow
python -B extrair.py
.\Editor\abrir_editor.bat
```

- [LEIAME.txt](LEIAME.txt) detalha a extração e a remontagem. `extrair.bat --refazer` descarta edições. Faça uma cópia antes de usá-lo.
- `montar.bat` acompanha as edições locais. A prévia opcional usa `build/preview/mods` se essa pasta existir. Se já existir uma configuração privada `Remasterizacao/mods-local.txt`, confira o destino antes de montar. Essa opção sincroniza o pacote com a pasta de mods indicada.
- `capturar.py` depende do ambiente de desenvolvimento do port, com o inspetor de texturas e o jogo compilado. O editor de lotes e os testes de biblioteca dependem de um acervo local.
- `empacotar.py` usa os objetos e as texturas presentes na raiz de trabalho. Para empacotar uma compilação nova com essa ferramenta, copie antes os objetos da plataforma desejada. Confira o conteúdo de `_pacote` antes de compartilhar.

### Ferramentas da revisão 502

Os utilitários abaixo dependem de materiais locais específicos. Execute-os em uma área de trabalho separada, mantendo os arquivos de origem intactos.

- Para preparar o verso, defina `YFM_HD_BASE` com a pasta de origem do mod e rode `python Remasterizacao/inventario502.py --base "$env:YFM_HD_BASE"`. O script `Remasterizacao/verso502.cjs` requer Node.js, `sharp`, a arte local `Remasterizacao/geracoes/457-ia.png` e o layout de recortes da revisão anterior.
- Para converter um pacote completo local, coloque o ZIP em `_pacote`, rode `python Remasterizacao/inventario502.py --pacote "nome-do-arquivo.zip"` e depois `python Remasterizacao/android502.py`. O conversor verifica integridade, referências de texturas e limites do formato Android. Os inventários não sobrescrevem arquivos existentes.

## Licenças e créditos

- [MIT](LICENSE) para o código do mod e as ferramentas mantidas aqui. Créditos da base preservados para PauloH-Gudang.
- [Yu-Gi-Oh! Forbidden Memories Re-Decomp](LICENSE-Re-Decomp.txt), de Unchiga e colaboradores, pelas ferramentas do port, incluindo a base do extrator.
- [PL_MPEG](pl_mpeg.h), de Dominic Szablewski, sob licença MIT.

As marcas, o jogo e os recursos gráficos pertencem aos respectivos titulares. A licença do código não abrange esses conteúdos.
