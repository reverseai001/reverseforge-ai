# ReverseForge + chaiNNer: texturas 2x para mods

O chaiNNer amplia. O motor faz o resto: inventário, classificação, lote, conferência, DDS e ZIP. Nenhuma tela nova. Comandos para o computador do dono: [TESTES_REAIS.md, etapa 6v](TESTES_REAIS.md).

```
pacote do jogo ─ take ─ sort ─ inventory ─ prepare ─ run (chaiNNer) ─ take ─ texture-packs ─ ZIP
                                              └────── um lote por vez ──────┘
```

| Comando (`rf chainner …`) | O que faz |
| --- | --- |
| `env` | Acha o chaiNNer, o Python dele, a placa e a precisão que ele vai usar |
| `inventory PACOTE --game ffxii` | Lê só nomes e tamanhos do pacote. Não tira nada |
| `inventory PROJETO T-… --csv arquivo.csv` | O mesmo para uma pasta já lida, com duplicatas e conjuntos de mapas |
| `engines` | TensorRT: converte cada modelo uma vez, compara com FP32 e guarda |
| `chains PASTA` | Os cinco modelos de chain, para abrir na janela |
| `prepare PROJETO T-…` | O próximo lote: `entrada/`, `chain.chn` e `lote.json` |
| `run LOTE` | Roda o chaiNNer sem janela. Abrir `chain.chn` e apertar Run dá no mesmo |
| `take LOTE` | Confere o que voltou, grava como o plano manda e guarda como resultado |
| `clean LOTE` | Apaga só o que estes passos gravaram e que continua igual |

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

## 2. TensorRT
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

- **Estados:** `ready` passou; `refused` foi convertido mas saiu diferente demais (média acima de 1,0 de 255, cor deslocada mais de 0,5, ou NaN); `not convertible` não foi convertido, com o motivo. Só `ready` é usado. Nada entra no lugar dos outros dois sozinho: para um modelo sem engine, prepare o lote sem `--engine tensorrt`.
- Uma engine só vale para a placa e a versão do TensorRT em que foi feita. Depois de trocar uma das duas, `prepare` recusa e pede para refazer.
- Os arquivos dos modelos só são lidos. O ONNX (até 120 MB) é temporário e sai no fim.
- **Por que não usar o nó Convert To ONNX:** ele exporta com tamanho livre. O arquivo está certo, mas o chaiNNer não consegue ler nele a escala da engine, e o DAT2 fica com mais operações.
- O nó Upscale do TensorRT não reduz para 2x nem cria borda. Por isso a chain reduz 4x para 2x com o filtro Box, e as imagens do lote já levam 16 pixels de borda, que `take` corta.

## 3. Modelos de chain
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

## 4. Classificação
Três respostas que não dependem uma da outra, cada uma com a confiança:
- **Categoria:** arquitetura, chão e terreno, céu e fundos, vegetação, objetos, personagens, NPCs, monstros, armas e equipamentos, tesouros, compartilhadas, outros.
- **Material:** pedra, madeira, metal, tecido, couro, pele, cabelo, vegetação, vidro, outros.
- **Mapa:** cor, normal, specular, roughness, oclusão, altura, metalness, opacidade, emissivo, combinado, desconhecido.

O que não tem resposta, ou tem respostas que se contradizem, sai na coluna `revisar` do CSV. `texture-kinds correct` responde por pasta e ensina os próximos.

**Mapas do FFXII.** Nos nomes do jogo há evidência de cor (sem final), normal (`_n`), specular (`_spec`) e `_dir`, cujo uso não está provado. **Não há evidência de roughness ou metalness.** O que cada canal do `_spec` faz não foi verificado.

## 5. O que foi reutilizado do motor
| Necessidade | Função existente |
| --- | --- |
| Ler um pacote sem extrair tudo | `inside.PACKS`, `texture-packs take --find` |
| Inventário, duplicatas, conjuntos de mapas | `texture_sets.scan` e `texture_kinds.sort` |
| Modelo por material | Perfil `remaster`, com as preferências do dono |
| DDS, mipmaps, alfa, defeitos | `dds.py`, `upscale.enlarge`, `defects.py` |
| Resultados, retomada, conferência | `texture_runs` |
| ZIPs, manifesto, conflitos, caminho do External File Loader | `modpacks`, agora também `--by theme` |

Novo: `chainner.py`, `chainner_side.py` (roda no Python do chaiNNer) e `texture_runs.receive`.

## 6. O que `take` recusa
Tamanho errado, transparência perdida ou deslocada, buracos novos, PNG de 16 bits, imagem trocada, canais invertidos, uma chain que passou a citar outro modelo. Um lote com falta nunca aparece como completo.

## 7. Referências externas
| Projeto | O que foi possível ver |
| --- | --- |
| [External File Loader (170)](https://www.nexusmods.com/finalfantasy12/mods/170) | Pasta `mods/deploy/ff12data`, dita por descrições públicas. O motor grava os ZIPs com ela |
| [PS2 HD Texture Pack (443)](https://www.nexusmods.com/finalfantasy12/mods/443) e [The Zodiac Age Remastered (292)](https://www.nexusmods.com/finalfantasy12/mods/292) | O site recusa leitura automática, e a busca não mostrou a organização interna. **Nada foi verificado.** O inventário da pasta do Vortex do dono responde isso |
| [FF12specgen](https://github.com/Zeneric09/FF12specgen) | O endereço não abriu como repositório público. **Nada foi verificado** |

## 8. Limites
- **Nada aqui rodou na RTX 5070 nem no jogo.** Com o chaiNNer real rodou um modelo só (SPAN V4), no processador, com sete imagens nossas.
- O caminho TensorRT só tem testes com substitutos: os computadores do GitHub não têm placa NVIDIA, e o chaiNNer nem carrega esses nós sem ela.
- Ganho de tempo e de memória do TensorRT: desconhecido até a etapa 6v.
- Nenhum ZIP feito por este caminho foi aberto pelo jogo.
