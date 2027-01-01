# Pacotes de jogos

Listar o que há em um pacote, sem extrair nem executar, e copiar **um** arquivo de cada vez para uma pasta sua. O pacote só é lido. Para trocar um arquivo e receber um pacote novo (BSA, BA2 e VBF): [MODIFICACAO.md](MODIFICACAO.md).

```bash
reverseforge pack-list JOGO.pak --find Textures --limit 20   # resposta curta; --hash lê o conteúdo e dá o SHA-256
reverseforge pack-take JOGO.pak "Caminho/arquivo.uasset" PASTA --authorized
reverseforge pack-assets JOGO.utoc --limit 10                # o que é textura, material, modelo e shader
```
No Studio, um pacote do projeto mostra a mesma lista em **Ver o que há dentro**.

| Formato | Onde aparece | Lista | Conteúdo |
| --- | --- | --- | --- |
| VBF | FFX/X-2 HD e FFXII The Zodiac Age | Sim | Sim |
| PAK, versões 1 a 15 | Unreal Engine 4 a 6 | Sim | Sem compressão, Zlib, Gzip e LZ4. Oodle, só com o `ooz` instalado (abaixo). Zstd só aparece com o nome da compressão |
| UTOC com UCAS, versões 1 a 12 | Unreal Engine 4.25 a 6.0 | Sim | Igual ao PAK. O `.ucas` precisa estar ao lado do `.utoc` |
| ARCHIVE, versão 12 | Cyberpunk 2077 (REDengine 4) | Sim; o nome só existe se o autor o deixou | O que não está em Oodle; o resto, só com o `ooz` instalado (abaixo) |
| BSA: Morrowind, 103, 104 e 105 | Morrowind, Oblivion, Fallout 3, New Vegas, Skyrim e Skyrim SE | Sim, com o hash de cada nome conferido | Sim (Zlib e LZ4). O XMem do Xbox 360 só aparece com o nome |
| BA2, versões 1, 2, 3, 7 e 8 | Fallout 4, Fallout 76 e Starfield | Sim, com o hash de cada nome conferido | Sim. As texturas saem com um cabeçalho `.dds` refeito a partir do índice. As do PlayStation (GNMF) não são lidas |
| UnityFS (`.bundle` e pacotes sem extensão) | Unity 5.3 ou mais nova; testado de 2019.2 a 2022.3 | Só com o UnityPy instalado (abaixo) | Texturas em `.dds` ou `.png`, malhas e animações em `.glb`; os outros objetos como estão guardados |

## O que a lista diz e o que não diz
- `count` e `bytes` são sempre do pacote inteiro. `partial: true` avisa que a lista mostrada foi cortada; `types` resume o resto por extensão.
- Só um arquivo com SHA-256 foi lido até o fim. `damaged`, `unsupported`, `password`, `deleted` e `elsewhere` dizem por que outro não foi.
- **Criptografia:** o motor informa que existe e para. Ele não pede, não procura e não aceita chave.
- `header_agrees` compara o índice com a soma guardada no pacote (VBF, PAK e ARCHIVE) ou cada nome com o seu hash (BSA e BA2). O UTOC não tem uma soma que o leitor confira.
- No UTOC o conteúdo está na forma que o jogo carrega, e não no `.uasset` do editor.

## O que cada arquivo é
`pack-assets` lê os arquivos e diz o que eles são **pelos bytes**, e não pela extensão. Cada linha traz em `by` no que se apoia.

| Tipo | O que diz |
| --- | --- |
| Textura | Formato, tamanho, níveis. `.dds` e asset da Unreal |
| Material e modelo | A classe na Unreal 5 e, a partir da 5.3, os pacotes de que ele precisa: do material se chega às texturas. No `.nif`, o jogo, as partes e as texturas que ele cita |
| Shader | DirectX (modelo e etapa) e Vulkan. De um contêiner da Unreal 5, `pack-shaders` diz a etapa e o material de cada um, mesmo em Oodle |

- Ter shaders de uma API **não prova** qual delas o jogo usa no computador.
- Um mod da Unreal vem sem o `global.utoc`. As classes comuns são conhecidas mesmo assim; para as outras, `--global CAMINHO\global.utoc` do jogo.
- **Não lido ainda:** o `.uasset` do editor e, antes da Unreal 5.3, a ligação entre material e textura.

## Modelos e movimentos da Unreal: opcional, com o CUE4Parse
Nada disto vem com o ReverseForge. Precisa do [.NET 10](https://dotnet.microsoft.com/download/dotnet/10.0) e do código deste repositório:

```
dotnet build tools/unreal-models/unreal-models.csproj -c Release -o %USERPROFILE%\ReverseForge\tools\unreal-models
python -m pip install "marauder==1.0.0"
python -m reverseforge.cli pack-take JOGO.utoc CAMINHO.uasset PASTA --as glb --authorized
```

- O `marauder` vai no mesmo Python do motor.
- **A lista de nomes:** quase todo jogo da Unreal 5 guarda os recursos sem os nomes das propriedades. O `marauder` os tira do executável do jogo (`Binaries\Win64\*-Shipping.exe`), sem abrir o jogo nem injetar nada. Isso é feito uma vez por versão e fica só neste computador, em `ReverseForge/unreal-names`, sem o nome do jogo. Se você já tem um `.usmap`, use `--names`. Um jogo sem executável é tentado com a lista de outro jogo já lido neste computador, da mesma versão da Unreal (ou da 5.1, para um jogo da 5.0); nesse caso informe a versão com `--engine`.
- **Mod sem o `global.utoc`:** dê o do jogo em `--textures`. Se a versão da Unreal não aparece no executável, diga-a em `--engine 5.1`.
- **Movimentos** saem do mesmo jeito (`--as glb`), com o esqueleto. Quem montou o programa antes de 01/01/2027 precisa montar de novo.
- **O que está em Oodle** precisa também do `ooz` (abaixo).
- **Volta em um pacote pequeno à parte**, com os mesmos vértices: [MODIFICACAO.md](MODIFICACAO.md). Conteúdo cifrado e executável protegido continuam fechados.

## Unity: opcional, com o UnityPy
O [UnityPy](https://github.com/K0lb3/UnityPy) (MIT) não vem com o ReverseForge. Instale no mesmo Python do motor:

```bash
python -m pip install "UnityPy==1.25.0"
```

- **Dependências:** ele traz outras bibliotecas, entre elas o `fmod_toolkit`, com o leitor de áudio FMOD, que tem licença própria. O motor não usa áudio.
- **Só o pacote pedido é lido.** Sozinho, o UnityPy procura arquivos que faltam na pasta em que o programa roda; o motor fecha esse caminho. Uma textura cujos pixels estão em outro arquivo aparece como `elsewhere`.
- **Um pacote criptografado continua fechado.** Um maior que 1 GiB aberto é recusado antes de abrir.
- **Trocar:** `pack-take --as png` para texturas, `--as glb` para malhas e animações, `pack-edit` e o fluxo `graphics-plan` funcionam como nos outros pacotes. Medidas: [BENCHMARK.md](BENCHMARK.md), seção 28.

## Oodle: opcional, instalado por você
A Unreal 5 e a REDengine guardam quase tudo em Oodle, que é compactação, e não proteção. O ReverseForge não traz nem baixa um leitor. Se você instalar o [ooz](https://github.com/zao/ooz) (GPL-3.0), ele passa a abrir esse conteúdo em PAK, UTOC e ARCHIVE:

```bash
git clone --recurse-submodules https://github.com/zao/ooz && cd ooz
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release -DOOZ_BUILD_BUN=OFF -DOOZ_BUILD_EXE=OFF && cmake --build build --config Release
```

Ponha a biblioteca criada em `ReverseForge/tools/ooz`, ou o caminho dela em `REVERSEFORGE_OODLE`.

- **Separado de propósito:** ele roda em um processo próprio. A licença dele fica nele, e uma falha com um arquivo danificado derruba só esse processo.
- **O tamanho é conferido** em cada bloco. Um pacote criptografado continua fechado.
- **Só leitura:** o motor não grava em Oodle.
- **Não testado:** a compilação e o uso no Windows.
- **Outros leitores avaliados:** o `kraken-decompressor` do PyPI só abre um dos métodos do Oodle e nenhum dos shaders das amostras; o `oozextract` se declara MIT, mas é uma tradução do `ooz`, que é GPL-3.0, então a licença é duvidosa.

## Como foi conferido
São quatro tipos de prova, e um não vale pelo outro:

| Prova | Situação |
| --- | --- |
| Testes sintéticos (arquivos nossos) | Todos os formatos |
| Testes independentes (gabarito do autor ou programa de terceiros) | PAK, UTOC, ARCHIVE, BSA e BA2 |
| Mods e projetos públicos | PAK, UTOC, ARCHIVE, BSA e BA2 |
| **Jogo comercial instalado** | **Nenhum ainda** |

Os números de terceiros estão no [BENCHMARK 19](BENCHMARK.md). A lista das amostras, com endereço, licença e SHA-256, está em `benchmarks/samples.json`; os arquivos não ficam no repositório. Para repetir:

```bash
python scripts/samples.py get PASTA_FORA_DO_REPOSITORIO
python scripts/samples.py check PASTA --repak REPAK --retoc RETOC --wolvenkit "dotnet WolvenKit.CLI.dll"
```

**Com arquivos nossos:**

| Formato | Quem escreveu o pacote | Resultado |
| --- | --- | --- |
| PAK | repak 0.2.3, 12 versões, com e sem compressão (`scripts/pilot-packs.py`, `packs-2.json`) | Lista igual à do repak em todos; conteúdo igual em todos os que o leitor abre; nenhum conteúdo errado |
| UTOC | retoc 0.1.5, 8 versões (`scripts/pilot-containers.py`, `containers-1.json`) | 1.504 nomes e conteúdos iguais em cada uma, e a peça sem nome aparece como sem nome |
| ARCHIVE | WolvenKit 9.1.1 no Linux, com arquivos CR2W feitos de JSON nosso | O WolvenKit devolve os mesmos bytes; nosso leitor lista os mesmos caminhos |
| VBF | O próprio teste, pelo formato que o vbf-fs documenta | Lido por inteiro. **Falta outra testemunha:** só um VBF verdadeiro responde |

`tests/test_packs.py` também altera bytes dos índices ao acaso: a resposta é uma lista ou um erro claro, nunca um conteúdo errado.

- O repak grava um índice quebrado quando comprime um arquivo vazio, e ele mesmo não o lê de volta. Nosso leitor também recusa.
- O WolvenKit só converte texturas no Windows. Lá ele leu as nossas e nós lemos as dele ([BENCHMARK 33](BENCHMARK.md)).
- **Ferramentas externas:** repak (Apache-2.0 ou MIT), retoc (MIT) e WolvenKit (GPL-3.0) rodaram como programas separados. Nada delas foi copiado nem é distribuído. O formato PAK/UTOC foi estudado no código do repak, do retoc e do CUE4Parse; BSA e BA2, nas descrições públicas da comunidade e nos arquivos de teste do bsa-rs (0BSD); o ARCHIVE, nos bytes de arquivos nossos.

## Um formato novo
Um módulo com a classe `Pack` (`rows`, `pieces`, `about`, `agrees`), uma linha em `PACKS` de `inside.py` e uma em `identify.py`. Lista, limites, exportação, comandos e Studio são os mesmos para todos.

## Teste no computador do dono
Está em [TESTES_REAIS.md](TESTES_REAIS.md): 6n para o Skyrim e o FFXII, 6m para os outros.
