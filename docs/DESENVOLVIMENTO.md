# Guia de desenvolvimento do Yu-Gi-Oh HD

[Início e compilação](../README.md) · [Referência de extração](../LEIAME.txt) · [Licença do projeto](../LICENSE)

Comece pelo caminho que o recurso percorre. Uma textura comum sai do disco, passa pelo índice de edição e chega ao jogo pelo manifesto. Personagens inteiros, peças de menu e a abertura também passam pelo código nativo. Se apenas a abertura falhar, comece pelos fluxos gerados por `videos.py` e pelo registro dos hooks em `abertura.c`.

## Onde fazer cada mudança

| Objetivo | Entrada e saída | Onde começar |
| --- | --- | --- |
| Encontrar uma textura | Família, endereço e paleta → pedido de leitura | [`_locais_do_jogo.py`](../_locais_do_jogo.py), [`codigo_telas.py`](../codigo_telas.py), [`bancos.py`](../bancos.py) |
| Reconstruir um quadro | Pedidos e comandos de desenho → PNG, vínculos e máscaras | [`extrair.py`](../extrair.py), [`comum.py`](../comum.py) |
| Publicar uma edição | PNG editado → colunas, entradas e índices do mod | [`montar.py`](../montar.py), [`variantes501.py`](../Remasterizacao/variantes501.py) |
| Corrigir expressões | Corpo, olhos e boca → pose única | [`quadros500.py`](../Remasterizacao/quadros500.py), [`personagens_hd.c`](../personagens_hd.c) |
| Alterar a abertura | MP4 → dois fluxos de texto → vídeo e áudio no jogo | [`videos.py`](../videos.py), [`abertura.c`](../abertura.c) |
| Alterar a interface | Ações do navegador → API local → biblioteca | [`editor.html`](../Editor/editor.html), [`hd.js`](../Editor/hd.js), [`hd.css`](../Editor/hd.css), [`servidor.py`](../Editor/servidor.py), [`hd.py`](../Editor/hd.py) |
| Capturar telas com o inspetor | Sessão isolada → captura → sprite editável | [`capturar.py`](../capturar.py), [`montar_telas.py`](../montar_telas.py) |
| Compilar e distribuir | Fontes e SDK → objetos. Objetos e recursos locais → pacote | [`compilar.py`](../compilar.py), [`empacotar.py`](../empacotar.py), [`android502.py`](../Remasterizacao/android502.py) |

## Trabalho em uma cópia isolada

1. Use um clone de desenvolvimento. Instale NumPy e Pillow com o Python 3.11 ou superior usado pelo editor. Para compilar os objetos nativos, siga os [comandos do projeto](../README.md#compilação-independente). O SDK é externo.
2. Antes de executar os scripts de edição, aponte `YFM_SOURCE` para o código do port e `YFM_USA_BIN` para a sua cópia da edição SLUS-01411. As variáveis são lidas ao importar `comum`.
3. Para trabalhar com os recursos, execute `python -B extrair.py` e preserve a pasta `.originais` junto com `indice.json`. A opção `--refazer` pode sobrescrever as alterações locais.
4. Para uma passagem de montagem, execute `python -B montar.py --uma-vez`. Para acompanhar edições contínuas, use `montar.bat`. Feche os dois processos desse atalho antes de abrir o editor web. Ele já refaz as camadas necessárias.
5. Mantenha `Remasterizacao/mods-local.txt` fora da cópia de testes. Esse arquivo ativa a sincronização com uma pasta de mods e permite retirar texturas obsoletas da cópia gerenciada. Para testar o espelhamento local, crie a pasta `build/preview/mods` no clone antes da montagem.

Os atalhos `.bat` iniciam os respectivos scripts Python. [`diagnostico.py`](../diagnostico.py) exporta amostras de arquivos do disco. [`resetar.py`](../resetar.py) move as capturas automáticas e a pasta `telas` para um backup. Ambos executam trabalho ao serem importados. Para verificar a sintaxe de todos os scripts sem acioná-los, use a verificação estática abaixo.

## Contratos entre extração e montagem

### Coordenadas, paletas e quadros

- O leitor do BIN entrega 2.048 bytes úteis por setor. Os deslocamentos `offset` e `clut_offset` são em bytes dentro do arquivo indicado em `archive`. A CLUT é a tabela de cores da imagem.
- `words` e `stride` contam palavras de 16 bits. Uma linha com 64 palavras armazena 256 pixels a 4 bits, 128 a 8 bits ou 64 a 16 bits, antes de recortes. O passo em bytes de uma linha à seguinte vale `2 * stride`.
- `bancos.ler_banco` procura caminhos por objeto, variante e animação. Se duas tabelas se sobrepõem e os índices são conhecidos, investigue `caminho_direto`. Uma paleta incorreta pode produzir uma forma plausível com cores erradas. Confira a sequência dos blocos em `codigo_telas.paleta`.
- Em uma montagem, `fx` e `fy` localizam a região visível no quadro montado. `x` e `y` localizam a origem na folha. A imagem `.dono.png` associa cada pixel à parte visível usando `id + 1`. O zero significa que nenhuma parte deve recebê-lo. O mapa acompanha os recortes durante o espelhamento.

### De uma alteração ao manifesto

`extrair.registrar` e `comum.hash_arquivo` precisam concordar sobre os pixels transparentes. Os dois ignoram o RGB escondido sob alfa zero e incluem as dimensões no cálculo. O cache `.hashes.json` reutiliza o resultado por caminho, data e tamanho. Para investigar uma imagem substituída sem mudança desses metadados, compare o hash calculado diretamente com o do índice.

Em `Montador`, o índice `dono` liga um caminho editável às camadas afetadas. Já `usam` liga uma camada às montagens que a utilizam. Essas estruturas resolvem dependências entre arquivos. O mapa de propriedade por pixel resolve a sobreposição dentro de um quadro.

1. `refazer` escolhe a base e aplica os recortes e partes editados. Uma coluna igual à original pode voltar a ser atendida pelo disco.
2. `gravar` reúne as saídas com as entradas do inspetor, agrupa regiões e acrescenta variantes de paleta ausentes. Uma entrada explícita deve conservar prioridade. `grupo_hd` referencia os itens originais em `textures/_editor` para permitir reedição.
3. `textures/manifest.json` é substituído por meio de um arquivo temporário. Os outros arquivos têm gravações separadas. Depois de uma interrupção, confira os índices e execute uma montagem completa antes de empacotar.

## Integração nativa

[`MemoriesModInit`](../personagens_hd.c) registra a revisão de desenho em `DisplayObject_RenderSpriteSheet` e delega a abertura a `Abertura_Init`. O código usa o banco 27 quando disponível e mantém compatibilidade com o banco 12. Quando existe um segundo banco adequado, as poses podem usar o 28. Ao alterar a distribuição da memória, confira também o vídeo, que libera os registros de sprites antes de reutilizar a área.

| Índice em `textures` | Produtor → consumidor | Invariante |
| --- | --- | --- |
| `personagens_inteiros/personagens.txt` | `escrever_personagens` → `ler_indice` e `achar` | A chave contém efeito, corpo, olhos e boca. A geometria é expressa em escala original. |
| `pecas_inteiras/pecas.txt` | `escrever_pecas` → `ler_pecas` e `achar_peca` | O banco de origem e o deslocamento do quadro identificam a peça. Assinatura e VRAM ajudam a distinguir reutilizações do mesmo endereço. |

A composição combina as poses parada (P), piscada (B) e fala (F) quando suas geometrias coincidem e as diferenças são compatíveis. A combinação (C) permite exibir os dois movimentos juntos. O caminho normal importa `quadros500.combinar`. O bloco de execução direta desse arquivo depende do ambiente histórico de produção.

Para evitar que o rosto desapareça, `render` só suprime os objetos de olhos e boca quando a pose completa foi reconhecida e carregada. Se uma pose falhar, confira o caminho do PNG e sua chave no índice. A função `por` faz outra tentativa após liberar entradas e depois aguarda novas chamadas. Alterar o momento dessa liberação exige verificar a troca entre poses em quadros consecutivos.

### Abertura e PL_MPEG

A conversão usa FFmpeg e pode baixar dependências na primeira execução. A ferramenta produz vídeo MPEG-1 de até 640 × 480 a 30 fps e áudio PCM estéreo de 16 bits a 22.050 Hz. Blocos de 57 bytes produzem linhas independentes de até 76 caracteres base64. Se o formato mudar, atualize `VERSAO_PREPARO` e os leitores em C juntos.

[`pl_mpeg.h`](../pl_mpeg.h) é uma dependência externa de Dominic Szablewski. Somente `abertura.c` define `PL_MPEG_IMPLEMENTATION`. O callback `carregar` fornece os bytes do vídeo sob demanda. O decodificador assume a posse do buffer e `fechar` libera os recursos. O som usa os serviços opcionais do host. Verifique o retorno ao filme do jogo quando o vídeo está ausente, o salto com Start e o desligamento durante a reprodução.

## Editor, histórico e restauração

O servidor escuta em `127.0.0.1:8765`. A presença conjunta de `indice.json` e `montar.py` seleciona o modo criador. Nesse modo, o servidor injeta o painel HD na página. No modo jogador, o editor usa o mapa reduzido disponível no pacote e a primeira cópia guardada em `textures/_editor/versao_do_mod` como referência de restauração.

- Os pedidos de gravação passam por `TRAVA`. Ela vale apenas no processo do servidor. O envio de uma imagem usa `/api/enviar`. A versão manual ganha histórico e proteção no modo criador.
- `/api/hd` recebe comandos de lote. A importação cria versões para revisão. A validação do piloto `000` habilita os demais lotes. A aprovação pode ocorrer com a instalação automática pausada.
- `hd.aplicar` compara as fontes, prepara backups das imagens que mudarão e recompõe as camadas. Uma exceção durante a aplicação dispara uma tentativa de restauração e remontagem. A restauração global pausa a instalação automática e conserva o histórico das versões manuais.

## Verificações antes de publicar

**Sem disco, imagens pessoais ou jogo aberto.** A partir da raiz, use PowerShell para conferir a sintaxe dos scripts versionados e dos módulos JavaScript.

```powershell
python -B -c "import ast,pathlib,subprocess; files=subprocess.check_output(['git','ls-files','*.py']).decode().splitlines(); [ast.parse(pathlib.Path(f).read_text(encoding='utf-8-sig'), filename=f) for f in files]; print(len(files))"
node --check Editor/hd.js
node --check Remasterizacao/verso502.cjs
```

O teste abaixo exercita o fim de ciclos de animação, uma entrada truncada, a deduplicação de variantes de cor, os hashes de transparência e o contrato de leitura da abertura. Execute após instalar NumPy e Pillow. As amostras são temporárias.

```powershell
@'
import base64
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image

import bancos
import comum
import extrair
import videos
from Remasterizacao.variantes501 import completar

assert bancos.fluxo(b'\xfc\x00\x00', 0, 3) == []
assert bancos.fluxo(b'\xfa\x10', 0, 2) is None
item = dict(archive="WA_MRG.MRG", bpp=4, clut_offset=0xEE5A20,
            offset=15587328, words=10, rows=48, file="exemplo.png")
itens = [item]
completar(itens)
completar(itens)
assert len(itens) == 2 and itens[1]["clut_offset"] == 0xEE5B20

with TemporaryDirectory() as pasta:
    p = Path(pasta)
    rgba = np.array([[[255, 0, 0, 255], [1, 2, 3, 0]]], dtype=np.uint8)
    imagem = p / "teste.png"
    Image.fromarray(rgba).save(imagem)
    rgba[0, 1, :3] = 0
    assert comum.hash_arquivo(str(imagem)) == extrair.digest_limpo(rgba)
    amostra = bytes(range(256))
    (p / "dados").write_bytes(amostra)
    videos._base64_em_linhas(str(p / "dados"), str(p / "fluxo"), "# teste")
    linhas = (p / "fluxo").read_text().splitlines()[1:]
    assert max(map(len, linhas)) == 76
    assert b"".join(map(base64.b64decode, linhas)) == amostra
print("OK")
'@ | python -B -
```

**Com acervo de testes.** [`Editor/teste_hd.py`](../Editor/teste_hd.py) depende da biblioteca do criador, do cache e do piloto com quinze imagens. Use `python -B Editor/teste_hd.py` em uma cópia separada com espaço para duplicar os arquivos de trabalho. Confira instalação, desfazer, pausa, proteção de edição manual e recuperação após falha de gravação. No jogo, verifique pelo menos uma transição de fala e piscada, uma peça espelhada, um recurso restaurado e a abertura com e sem vídeo personalizado.

### Distribuição

- [`mod.json`](../mod.json) é o manifesto de trabalho. [`release/mod.json`](../release/mod.json) identifica a revisão publicada. Ao revisar uma mudança de configuração, confira os dois.
- `empacotar.py` gera o ZIP antes de relatar referências ausentes. Confira as mensagens e o retorno da ferramenta. A pasta do mod deve conter os objetos corretos para a plataforma.
- [`inventario502.py`](../Remasterizacao/inventario502.py) captura os hashes de origem para [`verso502.cjs`](../Remasterizacao/verso502.cjs) ou para a conversão Android. O conversor confere o conjunto de arquivos, o objeto ARM64 traduzido, as referências e os limites de tamanho. A substituição deliberada de `LEIA-ME.txt` usa as [instruções do Android](../Remasterizacao/Android-502/Instalacao.txt).
- O [`.gitignore`](../.gitignore) permite arquivos específicos. Inclua explicitamente novos arquivos de código ou documentação, confira `git diff --cached --stat` e mantenha recursos extraídos, matrizes, históricos, configurações e pacotes pessoais fora do Git.
