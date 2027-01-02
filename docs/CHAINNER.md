# ReverseForge + chaiNNer: texturas 2x para mods

O chaiNNer amplia. O motor faz o resto: inventário, classificação, lote, conferência, DDS e ZIP. Nenhuma tela nova. Comandos para o computador do dono: [TESTES_REAIS.md, etapa 6v](TESTES_REAIS.md).

```
pacote do jogo ─ take ─ sort ─ inventory ─ prepare ─ run (chaiNNer) ─ take ─ texture-packs ─ ZIP
                                              └────── um lote por vez ──────┘
```

| Comando (`rf chainner …`) | O que faz |
| --- | --- |
| `env` | Acha o chaiNNer, o Python dele, a placa e a precisão que ele vai usar |
| `inventory PACOTE --game ffxii` | Lê nomes, tabelas e modelos do pacote, e usa o que `texture-vision look` já viu. Não tira nada |
| `inventory PROJETO T-… --csv arquivo.csv` | O mesmo para uma pasta já lida, com duplicatas e conjuntos de mapas |
| `go PROJETO T-…` | Tudo de uma vez: inventário e, lote após lote, `prepare`, `run`, `take` e `clean` |
| `adopt ARQUIVO.engine` | TensorRT: aceita uma engine que você compilou, depois de comparar com FP32 |
| `engines` | TensorRT: converte o que ainda não tem engine, compara com FP32 e guarda |
| `speed` | Cronometra PyTorch e a engine, por etapas e em lote |
| `chains PASTA` | Os cinco modelos de chain, para abrir na janela |
| `prepare PROJETO T-…` | O próximo lote: `entrada/`, `chain.chn` e `lote.json` |
| `run LOTE` | Roda o chaiNNer sem janela. Abrir `chain.chn` e apertar Run dá no mesmo |
| `take LOTE` | Confere o que voltou, grava como o plano manda e guarda como resultado |
| `clean LOTE` | Apaga só o que estes passos gravaram e que continua igual |
| `show PROJETO T-… --out PASTA` | Original e resultado lado a lado, em folhas numeradas, para aprovar a olho |
| `go … --find CAMINHO --again` | Refaz só essas texturas. Vale o resultado mais novo; o anterior fica até lá |

## 1. Ambiente
**Não reutilize o `gpu-env` no chaiNNer.** O chaiNNer instala no Python que usa, e fixa versões próprias (`numpy 1.24.4`, `Pillow 9.2.0`, `torch 2.7.0+cu128`, `onnx 1.16.0`). Ligado ao `gpu-env`, ele trocaria os pacotes do motor. Fique com o **Python integrado** do chaiNNer e instale nele, pelo Dependency Manager, PyTorch, ONNX e TensorRT. Os modelos não são copiados: a chain aponta para a pasta onde eles já estão.

| Assunto | O que se sabe | De onde |
| --- | --- | --- |
| RTX 5070 (Blackwell) | `torch 2.7.0+cu128`, que o chaiNNer fixa, é a primeira versão com CUDA 12.8, a que traz a arquitetura da placa (`sm_120`) | Código do chaiNNer e [PyTorch 2.7](https://pytorch.org/blog/pytorch-2-7/) |
| Tensor Cores | Não há o que ligar: quem os usa é o CUDA, conforme a precisão pedida (TF32, FP16 ou BF16). O ganho na sua placa não foi medido | [PyTorch](https://docs.pytorch.org/docs/main/notes/numerical_accuracy.html) |
| TF32 | O chaiNNer não tem essa opção e não a muda. Pelo padrão do PyTorch, FP32 usa TF32 nas convoluções e não nas multiplicações de matriz. `env --authorized` mostra o que vale na placa | Código do chaiNNer e [PyTorch](https://docs.pytorch.org/docs/main/notes/numerical_accuracy.html) |
| TensorRT | `tensorrt 10.15.1.29`, `cuda-python 13.1.1`, driver 580 ou mais novo | Código do chaiNNer |
| Linha de comando | `chaiNNer run arquivo.chn` funciona sem janela. Depois de alguns erros ele **não encerra**; o motor percebe e o encerra | Executado no GitHub, Linux e Windows |

### Precisão dentro do chaiNNer 0.26.1
| Caminho | FP32 | FP16 | BF16 |
| --- | --- | --- | --- |
| PyTorch | Sim | Uma chave para todos. DAT2 (PBRify V4 e UltraSharp V2) fica em FP32 **sem aviso** | Não existe |
| TensorRT | Sim | Sim | Sim |

- A chave FP16 só vale depois de estar gravada em `settings.json`, o que acontece ao abrir Settings uma vez. Até lá o cálculo é FP32, mesmo que a janela mostre outra coisa.
- No caminho PyTorch não há verificação de números inválidos.
- No TensorRT, se a placa ou a versão não tiver a precisão pedida, o chaiNNer **continua em FP32** e deixa só uma linha no log. Por isso o motor pergunta antes e recusa.
- FP16 e BF16 no TensorRT são permissões: camadas isoladas podem ficar em FP32.

O motor do ReverseForge (sem chaiNNer) tem `--precision fp32`, `fp16`, `bf16` e `fast`. Nenhum deles troca de precisão ou de modelo sozinho. FP32 é o padrão.

## 2. TensorRT ou PyTorch
**O padrão é PyTorch.** TensorRT é uma escolha, e só compensa onde a medição disser. `prepare` e `go` têm três opções:

| `--engine` | O que faz |
| --- | --- |
| `pytorch` | Padrão |
| `tensorrt` | Só texturas cujo modelo tem engine aprovada. As outras esperam e são ditas pelo nome; nada passa para o PyTorch sozinho |
| `auto` | O mais rápido para cada modelo e tamanho de lote, pelo que `speed` mediu **neste computador**. Sem medição, PyTorch. O motivo fica em `lote.json` |

### O que o dono mediu na RTX 5070 (02/01/2027)
PBRify V4, uma imagem RGB de 256×256, 4x e depois Box para 2x, na janela do chaiNNer:

| Caminho | Tempo |
| --- | ---: |
| TensorRT BF16, tile 256 | 11 s, em duas execuções |
| PyTorch, tile automático | cerca de 1 s |
| PyTorch, tile 256 | cerca de 1 s |

A engine foi compilada em 18 min 31 s, tem 81,1 MiB, e o TensorRT avisou que cortou constantes ao converter para BF16. As imagens são muito parecidas a olho. **A diferença em números e a precisão que a engine usa de fato ainda não foram medidas.**

O que o código do chaiNNer 0.26.1 explica:
- Ele carrega a engine uma vez **por execução da chain** e a descarta no fim. Em uma imagem só, a carga conta inteira; em um lote, uma vez. Se é isso que ocupa os 11 s, só `speed` dirá.
- O nó do TensorRT exige tiles exatos e não cria borda, então o lote leva 16 pixels a mais de cada lado. Com uma engine de 256, isso custa pixels que o PyTorch com tile automático não calcula:

| Textura | Tiles de 256 | Pixels calculados, contra a textura |
| ---: | ---: | ---: |
| 256×256 | 4 | 4 vezes |
| 512×512 | 9 | 2,3 vezes |
| 1024×1024 | 25 | 1,6 vez |

### Medir: `rf chainner speed --models pbrify-v4 --authorized`
- **Por etapas**, no Python do chaiNNer: carregar o arquivo, iniciar, primeiro tile, e depois, com a placa aquecida, cálculo, transferência, junção dos tiles, redução e gravação. Os dois caminhos recebem as mesmas imagens, os mesmos tiles e a mesma redução, e se revezam em três rodadas.
- **Em lote**, no chaiNNer de verdade: 16 texturas pela engine, pelo PyTorch com tile automático e pelo PyTorch com o tile da engine. Separa o começo (programa, modelo, primeira imagem) do ritmo, e diz a partir de quantos megapixels a engine compensa.
- Só usa engine já aprovada. Não compila nada, e as imagens temporárias saem no fim.

### Uma engine que você compilou
```powershell
rf chainner adopt "C:\...\modelo.engine" --model pbrify-v4 --precision bf16 --authorized
```
1. O arquivo **fica onde está**: não é copiado, mudado nem apagado. O motor guarda o caminho e o SHA-256.
2. Confere se abre nesta placa, com tamanho único, 3 canais e a escala do modelo. Aceita as do nó do chaiNNer, que dizem tamanho livre mas só têm um.
3. Compara com o mesmo modelo em FP32: cor, pretos e brancos puros (onde o corte de constantes apareceria), NaN, tempo e memória.
4. Passa imagens de vários tiles, e uma menor que o tile, por uma chain de verdade e as compara com FP32 cortado nos mesmos lugares.
5. Procura a **precisão efetiva**. Uma engine compilada do jeito comum só guarda o nome das camadas ([NVIDIA](https://docs.nvidia.com/deeplearning/tensorrt/latest/inference-library/engine-tools.html)), então o motor mede se o erro dela se parece com o do modelo em BF16 (`behaves_like`). Isso não separa FP16 de TF32.

| Limite, de 255 | Recusa acima de | BF16 medido aqui | Outro modelo no lugar |
| --- | ---: | ---: | ---: |
| Média | 1,0 | 0,26 | 3,5 |
| Pior quadrado de 16 pixels | 3,0 | 0,68 | 8,5 |
| Cor deslocada | 0,5 | 0,23 | |
| Linha atravessando a imagem (emenda) | 1,5 | 0,52 | 13,7 |

Também recusa emenda, borda ou área vazia que o FP32 não tenha. De onde vêm os números: [BENCHMARK 48](BENCHMARK.md). Só use engines que você mesmo compilou: abrir uma executa código que está dentro dela.

Aprovada, ela vale para todos os lotes, e `engines` não compila esse modelo de novo.

### Compilar pelo motor
`rf chainner engines --authorized` faz, para cada modelo:
1. Exporta para ONNX com um tamanho fixo, no Python do chaiNNer.
2. Roda uma chain que cria a engine, pelos nós do próprio chaiNNer.
3. Compara com o mesmo modelo em FP32: imagem, cor por canal, NaN, tempo e memória.
4. Guarda em `ReverseForge\chainner\engines` com o recibo. Os lotes seguintes a reutilizam.

| Modelo | Arquitetura | Precisão | Tile |
| --- | --- | --- | ---: |
| PBRify V4 | DAT2 | BF16 | 256 |
| UltraSharp V2 | DAT2 | BF16 | 256 |
| PBRify SPAN V4 | SPAN | FP16 | 512 |
| RealisticRescaler | ESRGAN | FP16 | 512 |

Os tiles são um ponto de partida para 12 GB, **não uma medida da RTX 5070**. `--tile` e `--precision` mudam os dois.

- **Estados:** `ready` passou; `refused` foi convertido mas saiu diferente demais (tabela acima) ou com NaN; `not convertible` não foi convertido, com o motivo. Só `ready` é usado. Nada entra no lugar dos outros dois sozinho: para um modelo sem engine, prepare o lote sem `--engine tensorrt`.
- Uma engine só vale para a placa e a versão do TensorRT em que foi feita. Depois de trocar uma das duas, `prepare` recusa e pede para refazer.
- Os arquivos dos modelos só são lidos. O ONNX (até 120 MB) é temporário e sai no fim.
- **Por que não usar o nó Convert To ONNX:** ele exporta com tamanho livre. O arquivo está certo, mas o chaiNNer não consegue ler nele a escala da engine, e o DAT2 fica com mais operações.
- O nó Upscale do TensorRT não reduz para 2x nem cria borda. Por isso a chain reduz 4x para 2x com o filtro Box, e as imagens do lote já levam 16 pixels de borda, que `take` corta.

## 3. A sequência inteira
`rf chainner go PROJETO T-… --authorized`, ou `scripts\produzir.ps1`, que também cria o projeto, lê a pasta e faz os ZIPs.

- **Parar e continuar:** interrompido em qualquer ponto, o mesmo comando segue do lote aberto. Imagem pela metade é refeita; imagem pronta, não.
- **Registro**, na pasta dos lotes: `producao.json` (estado, etapa, quantas de quantas, tempos, recusadas, faltantes, erros), `producao.jsonl` (cada acontecimento) e `inventario.csv`.
- **Falta alguma imagem:** ele tenta mais uma vez. Se ainda faltar, o lote fica como está, os nomes são listados e os próximos lotes seguem. `--retry` tenta de novo mais tarde.
- **O que fica de fora:** no fim ele diz quantas texturas mantêm o original e por quê, por exemplo porque ninguém sabe que mapa são.
- **Limpeza:** só depois de um lote completo, e só arquivos que ele gravou e que continuam iguais. Modelos, engines e texturas originais nunca entram.
- **Ajuste manual:** `--batches 1` para depois de um lote. Ou use `prepare`, abra `chain.chn`, mude o que quiser, aperte Run e chame `go`: ele recebe o que a janela fez. Uma chain alterada não é rodada por ele.
- Uma janela por vez: a segunda avisa e sai.
- **Um resultado ruim:** `texture-set settle … --paths CAMINHO --model ID`, `keep` ou `auto` muda só essa textura e as cópias iguais. Só uma cor provada recebe modelo, e a regra perde o efeito se a textura for corrigida para outro mapa. Roteiro, comandos e critérios: [TESTES_REAIS, 6x](TESTES_REAIS.md#6x-o-primeiro-lote-real-2x-branch-claudeadvanced-engine-a).

## 4. Modelos de chain
O formato foi lido no código do chaiNNer 0.26.1 (`4c4ca34ae8a2`): JSON com `version`, `content`, `timestamp`, `checksum` (MD5 do conteúdo) e `migration` 45. O motor escreve o próprio arquivo; nenhum código do chaiNNer (GPL-3.0) foi copiado.

| Modelo | Conexões |
| --- | --- |
| `albedo` | Load Images → Upscale Image (2x) → Save Image |
| `rgba`, `personagens` | Load Images → Split Transparency; cor → Upscale Image; alfa → Resize 200% Catmull-Rom; os dois → Merge Transparency → Save Image |
| `normal` | Load Images → Resize 200% Catmull-Rom, sem gama → Normalize Normal Map → Save Image |
| `escalar` | Load Images → Resize 200% Catmull-Rom, sem gama → Save Image |
| Com TensorRT | O Upscale Image (PyTorch) vira Load Engine → Upscale Image (TensorRT) → Resize 50% Box |

- As cinco chains com PyTorch rodaram no chaiNNer 0.26.1 real, no Linux e no Windows do GitHub, com o PBRify SPAN V4 no processador. As variantes com TensorRT só foram conferidas contra o código.
- No PyTorch, *Custom scale* fica ligado em 2: o modelo roda em 4x e o chaiNNer reduz com Box. Lanczos não aparece em nenhuma chain.
- Normais e mapas de valores não passam por modelo de cor. Por padrão o plano mantém o original deles; só entram em um lote com `texture-set settle --maps exact` e `prepare --maps`.
- Alfa que guarda dados não vai ao chaiNNer. O motor trata esses arquivos canal por canal.

## 5. Classificação
Três respostas que não dependem uma da outra, cada uma com a confiança:
- **Categoria:** arquitetura, chão e terreno, céu e fundos, vegetação, objetos, personagens, NPCs, monstros, armas e equipamentos, tesouros, compartilhadas, outros.
- **Material:** pedra, madeira, metal, tecido, couro, pele, cabelo, vegetação, vidro, outros.
- **Mapa:** cor, normal, specular, roughness, oclusão, altura, metalness, opacidade, emissivo, combinado, desconhecido.

O que não tem resposta, ou tem respostas que se contradizem, sai na coluna `revisar` do CSV. `texture-kinds correct` responde por pasta e ensina os próximos.

**Mapas do FFXII.** `_n` é normal, `_spec` é specular e `_dir` não tem uso provado, também antes dos hashes. Nome sem final só é cor com prova. **Não há evidência de roughness ou metalness.** Os canais do `_spec` são valores, e ele nunca passa por modelo de cor.

**O inventário de um pacote usa o classificador inteiro**, com o que o próprio pacote diz dos seus arquivos. Só os pixels ficam para depois de tirar as texturas. A causa do primeiro resultado ruim e o que mudou: [RECONHECIMENTO.md](RECONHECIMENTO.md).
- Os modelos do jogo são lidos uma vez e guardados. `--names-only` pula essa leitura.
- `--first N` escolhe N materiais conhecidos, com cor e outros mapas, para um primeiro lote pequeno. `produzir.ps1 -Primeiro N` faz isso e já tira só essas texturas.
- `measures` separa cobertura, confiança e desconhecidas. Precisão, só com `texture-sample`.

## 6. O que foi reutilizado do motor
| Necessidade | Função existente |
| --- | --- |
| Ler um pacote sem extrair tudo | `inside.PACKS`, `texture-packs take --find` |
| Inventário, duplicatas, conjuntos de mapas | `texture_sets.scan` e `texture_kinds.sort` |
| Modelo por material | Perfil `remaster`, com as preferências do dono |
| DDS, mipmaps, alfa, defeitos | `dds.py`, `upscale.enlarge`, `defects.py` |
| Resultados, retomada, conferência | `texture_runs` |
| ZIPs, manifesto, conflitos, caminho do External File Loader | `modpacks`, agora também `--by theme` |

Novo: `chainner.py`, `chainner_side.py` (roda no Python do chaiNNer) e `texture_runs.receive`.

## 7. O que `take` recusa
Tamanho errado, transparência perdida ou deslocada, buracos novos, PNG de 16 bits, imagem trocada, canais invertidos, uma chain que passou a citar outro modelo. Um lote com falta nunca aparece como completo.

## 8. Referências externas
| Projeto | O que foi possível ver |
| --- | --- |
| [External File Loader (170)](https://www.nexusmods.com/finalfantasy12/mods/170) | Pasta `mods/deploy/ff12data`, dita por descrições públicas. O motor grava os ZIPs com ela |
| [PS2 HD Texture Pack (443)](https://www.nexusmods.com/finalfantasy12/mods/443) e [The Zodiac Age Remastered (292)](https://www.nexusmods.com/finalfantasy12/mods/292) | O site recusa leitura automática, e a busca não mostrou a organização interna. **Nada foi verificado.** O inventário da pasta do Vortex do dono responde isso |
| [FF12specgen](https://github.com/Zeneric09/FF12specgen) | O endereço não abriu como repositório público. **Nada foi verificado** |

## 9. Em que pé está
| Parte | Implementado | Teste automático | Validado na RTX 5070 |
| --- | --- | --- | --- |
| Cinco chains com PyTorch, volta, ZIPs | Sim | chaiNNer real, no processador, com SPAN V4 | Não |
| `go` e `produzir.ps1` | Sim | chaiNNer real, Linux e Windows | Não |
| Tiles, bordas e emendas | Sim | chaiNNer real, com PyTorch em tiles pequenos | Não |
| Compilar uma engine | Sim, `engines` | Só substitutos | **Uma, pelo dono, na janela do chaiNNer.** Pelo comando, não |
| Usar a engine no chaiNNer | Sim | Só substitutos | **Uma imagem de 256, pelo dono, na janela** |
| `adopt`: comparação com FP32 e precisão efetiva | Sim | Só substitutos | Não |
| `speed`: etapas e lote | Sim | Lote: chaiNNer real com PyTorch. Etapas: substitutos | **Só o tempo total de uma imagem, pelo dono** |
| Primeiro lote do FFXII | Pronto para rodar | – | Não |
| Pacote visto no jogo | – | – | Não |

## 10. Limites
- Com o chaiNNer real rodou um modelo só (SPAN V4), no processador, com imagens nossas.
- O caminho TensorRT só tem testes com substitutos: os computadores do GitHub não têm placa NVIDIA, e o chaiNNer nem carrega esses nós sem ela.
- O TensorRT foi mais lento em uma imagem. Em lote, não se sabe até `speed` rodar na placa.
- Nenhum ZIP feito por este caminho foi aberto pelo jogo.
