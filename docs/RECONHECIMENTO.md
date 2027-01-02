# Reconhecimento de texturas: auditoria depois do primeiro inventário real
Auditoria de 02/01/2027, pedida pelo dono ([DIRETRIZES.md](DIRETRIZES.md)). "Antes" é o commit `10b66ba`. **O reconhecimento não está pronto:** a precisão no FFXII ainda não foi medida. A seção 6 diz como medir.

## 1. Causa raiz
O inventário de um pacote não usava o classificador. Chamava uma função simples que só lê nomes.

| O que se viu | Por quê | Onde, em `10b66ba` |
| --- | --- | --- |
| 4,39% de materiais | `chainner inventory ARQUIVO.vbf` chamava `kinds.tell(nome)` para cada arquivo. Para material, ela só procura 78 palavras em inglês e português, como `stone` e `wood`. `aircon` não está na lista | `chainner.py:195`, `texture_kinds.py:143` |
| 9.529 compartilhadas como cor | O final do nome era lido depois dos hashes, e por isso `_n` e `_spec` não eram vistos | `texture_kinds.py:85` (`_stem`) |
| 21.788 cores e só 1 desconhecido | O pacote de conhecimento do FFXII dizia que nome sem final é cor. Assim, toda falha virava "cor", com confiança média, em vez de "não sei" | `texture_packs/ffxii.json:171`, `texture_kinds.py:101` |
| Ninguém percebeu antes | Nenhum teste tinha um nome com hash, e nenhum pacote real havia sido lido. O BENCHMARK 22 já avisava que nome sem final não prova cor; a regra do FFXII contrariava essa medida | `tests/` |

**Os pixels não eram vistos nesse comando.** Nenhum arquivo era aberto. Eles só entram depois que as texturas saem do pacote e passam por `texture-set scan`.

## 2. Quem usava o quê
| Evidência | Studio e motor (pasta já tirada) | `chainner inventory PACOTE` antes | Agora |
| --- | --- | --- | --- |
| Regras do jogo e palavras do nome | Sim | Sim | Sim |
| Final do nome antes dos hashes | Não | Não | **Sim** |
| Pixels, formato e vetores | Sim | Não | **Sim, depois de `texture-vision look PACOTE`.** Nada sai do pacote para o disco, e `looked_at_pixels` diz quantas texturas foram medidas |
| Suas correções anteriores e palavras ensinadas | Sim | **Não** | **Sim** |
| Outros mapas do mesmo material | Sim | **Não** | **Sim** |
| Tabelas do jogo que dão o nome original das compartilhadas | Não existia | Não existia | **Sim, nos dois** |
| Materiais dos modelos: qual textura é usada como cor | Não | **Não** | **Sim, nos dois** |
| O que o objeto é, pelos modelos que usam a textura | Só com `--models` | **Não** | **Sim, nos dois** |
| Modelo que olha a imagem | Só por um comando à parte (`sort --look`) | Não | **Sim, em todos**: inventário, `sort`, amostra, receita, `produzir.ps1` e MCP (seção 8) |

O Studio, o motor e a receita `texture-pipeline` sempre chamaram a mesma função, `texture_kinds.sort`. Só o inventário do pacote tinha um caminho próprio. Agora os dois usam `texture_kinds.judge`; não há outro classificador.

## 3. O que já existia e estava desligado
- **Leitor de materiais da PhyreEngine** (`phyre_mesh.materials`, `purpose.PHYRE`). Servia para exportar modelos. Era a prova mais forte e não chegava ao reconhecimento.
- **Objeto pelos modelos** (`texture_users`): só por um comando à parte.
- **Memória de correções e palavras ensinadas**: só na pasta já tirada.
- **Busca da textura que um modelo cita** (`phyre.finder`): não conhecia a pasta compartilhada.

## 4. O que o próprio jogo diz
Fatos da documentação do [ffxii-tza-tools](https://github.com/StyuDEV/ffxii-tza-tools) (MIT), que os autores dizem ter conferido nos arquivos do jogo. **Nós ainda não os conferimos no seu pacote.**
- O jogo guarda uma vez só a textura que vários mapas usam, em `shared/map`, com dois hashes no nome. Duas tabelas, `phyremaps.txt` e `idmaps.txt`, dizem de quem ela é.
- O modelo cita só a textura de cor. O jogo procura `_n` e `_spec` pelo nome dela.
- Os canais de `_spec` são valores separados. Não são cor nem roughness.

`texture_proof.py` lê isso do pacote, uma vez, e guarda no seu computador. Se a tabela faltar ou tiver outra forma, ele diz e não adivinha.

## 5. O que foi corrigido
1. Os hashes são ignorados só na leitura. Nome e caminho não mudam.
2. Nome sem final só é cor com prova: um modelo usa assim, há outro mapa do mesmo material, ou os canais variam juntos como em uma foto ([BENCHMARK.md](BENCHMARK.md), 49). Sem prova, fica desconhecido. A mesma regra vale agora para o Skyrim.
3. Os mapas são agrupados pelo nome original que a tabela dá. Dois `aircon_00` de lugares diferentes não se misturam.
4. Se o modelo, o nome e os pixels se contradizem, a resposta fica aberta.
5. Textura sem mapa conhecido mantém o original. Nem o plano nem o lote do chaiNNer dão a ela um modelo de cor.
6. **Dois erros que inflariam a cobertura, achados na auditoria:** três correções em `shared/map` valeriam para as 9.529 texturas da pasta, e um código de lugar como `rbn` seria aprendido como material. Os dois foram fechados.

## 6. Quatro números que não se misturam
`chainner inventory` mostra em `measures`, para mapa, material e objeto: **cobertura**, **confiança** (`sure` e `likely`), **desconhecidas** e **quem respondeu**. A **precisão** sai vazia, porque só uma pessoa pode dizê-la:
```
texture-sample draw PROJETO PACOTE --out PASTA --count 200 --authorized
texture-sample score PASTA
```
- O primeiro sorteia texturas de cada parte do pacote, tira só essas e grava figuras numeradas e uma tabela vazia. Nem o nome nem a resposta do motor aparecem, para não influenciar você.
- O segundo compara, com margem de erro e peso de cada parte do pacote. `safety.and_are_no_color` lista o que iria para um modelo de cor sem ser cor: **precisa estar vazio.**
- Com menos de 30 respostas rotuladas, `enough` fica falso.

## 7. O que esperar no FFXII
- **Mapas:** cerca de 3.036 normais e 3.000 speculars deixam de ser cor. Os desconhecidos vão **aumentar**, e isso é certo: antes eram palpites.
- **Materiais:** a cobertura vai continuar baixa. Nem nomes, nem modelos, nem tabelas dizem que `aircon` é metal. Isso não impede o upscale, porque o que protege a textura é o tipo de mapa.
- **O que aumenta os materiais com honestidade:** `open_words` lista as palavras sem resposta que cobrem mais materiais. Corrigir dois materiais com a mesma palavra ensina os outros ([BENCHMARK.md](BENCHMARK.md), 45: 98,8% certos em nomes públicos).

## 8. Reconhecimento visual
### O que a auditoria achou no SigLIP 2
Ele existia e quase ninguém o usava. Só `texture-kinds sort --look` o chamava. O inventário do pacote, a receita, `produzir.ps1`, a amostra e o MCP não sabiam dele. Cada uso olhava tudo de novo, porque nada ficava guardado, e sempre no processador. Agora ele é um dos provedores abaixo.

### Como funciona
Nenhum modelo classifica sozinho. Cada um é mais uma fonte de `texture_kinds.judge`, o classificador único.

1. **Barato primeiro.** Regras do jogo, tabelas, modelos 3D, nomes e pixels respondem antes. Mapas técnicos nem são mostrados a um modelo.
2. **Um modelo olha uma vez** (`texture-vision look`). Ele guarda um vetor por imagem, pelo hash, em `ReverseForge/texture-vectors/eyes.db`. A mesma imagem não é vista duas vezes, nem em outro projeto. Se parar no meio, continua de onde estava.
3. **Duas formas de responder:** comparar com exemplos públicos que vêm no motor, ou com as figuras que **você** nomeou.
4. **Qwen3-VL só no que sobrar** (`texture-vision ask`). Ele ouve a mesma pergunta duas vezes, com as opções em outra ordem. Resposta que muda é descartada, e a que fica é só uma sugestão para você: a textura continua desconhecida.

**Quem vence quando há desacordo,** do mais forte ao mais fraco: você; a mesma imagem já respondida; provas do jogo; regras do jogo; mapas irmãos e modelos 3D; nome; figura parecida com uma que você nomeou; exemplos públicos. A voz mais fraca que discorda fica registrada em `against`, e no CSV em `revisar`. Duas vozes da mesma força que discordam deixam a resposta aberta. **Nenhum modelo visual diz o tipo de mapa.**

**Quatro respostas independentes:** objeto, mapa, material (`stone`) e submaterial (`brick`). Um submaterial que contradiz o material não é aceito.

### Aprender com poucas figuras
`texture-vision pick` junta as texturas parecidas e mostra só as que representam mais outras. `teach` leva a sua palavra às parecidas, com travas:
- só sai direto de uma figura que você nomeou, nunca de outra que a recebeu;
- precisa estar claramente à frente de qualquer outra palavra; material exige folga maior que objeto, e os exemplos públicos precisam apontar o mesmo material;
- se as suas próprias figuras se contradizem, a folga aumenta ou nada é levado;
- duas figuras suas, iguais e com palavras diferentes, deixam a resposta aberta;
- no máximo 400 texturas por figura.

### Três conjuntos que não se misturam
| Conjunto | No benchmark público | No seu jogo |
| --- | --- | --- |
| Aprender | ambientCG | `folhas`, as que `pick` escolheu |
| Calibrar os limites | Parte do Poly Haven e metade do 0 A.D. | Não precisa: os limites vêm prontos |
| Medir | Outra parte do Poly Haven e a outra metade do 0 A.D. | `amostra`, sorteada antes. O motor se recusa a aprender com ela |

### Provedores
Todos opcionais. Sem nenhum, tudo funciona como antes e a saída diz o que falta.

| Provedor | Tamanho | Licença | Papel | Medido ([BENCHMARK.md](BENCHMARK.md), 50 e 51) |
| --- | ---: | --- | --- | --- |
| **DINOv2 small** | 88 MB | [Apache-2.0](https://github.com/facebookresearch/dinov2/blob/main/LICENSE) | **Padrão.** Compara com exemplos públicos e leva a sua palavra | Com 30 figuras: objeto 68% de cobertura e 97% de acerto; material 8% e 93% |
| DINOv2 base | 346 MB | Apache-2.0 | Opcional | Cobre menos objetos que o small |
| **DINOv3 small** | 86 MB | [Própria da Meta](https://ai.meta.com/resources/models-and-libraries/dinov3-license); exige `--accept-license` | Leva a sua palavra de **objeto**, quando está instalado | 74% e 98% |
| DINOv3 base | 343 MB | A mesma | Opcional | 70% e 98%: não compensa |
| SigLIP 2 base | 1,5 GB | [Apache-2.0](https://huggingface.co/google/siglip2-base-patch16-224) | Opcional. Compara com exemplos públicos; não leva a sua palavra | Material no jogo público: 28% e 95%. Com as frases antigas, 3% de cobertura |
| Qwen3-VL 4B ou 8B | 3 ou 5,8 GB | [Apache-2.0](https://huggingface.co/Qwen/Qwen3-VL-4B-Instruct-GGUF); [llama.cpp](https://github.com/ggml-org/llama.cpp), MIT | **Só sugere.** Nunca vira resposta | 4B: 62% de acerto em material, 44% em objeto. 8B não medido |

Nenhum peso está no repositório. Cada arquivo tem versão e SHA-256 fixos. Os exemplos que acompanham o motor (`reverseforge/vision/`) são só números tirados de imagens CC0 do ambientCG. Os do DINOv3 não são distribuídos, por causa da licença dele.

### Limites conhecidos
- **Material continua difícil.** Sem rótulos, só pedra e planta são respondidas, em um quarto das figuras ou menos. Espere muitos desconhecidos no FFXII.
- Objeto só é respondido a partir das figuras que você nomear.
- Com menos de quatro palavras diferentes nas suas figuras, a palavra só vai para o que é quase igual.
- Os números são de figuras públicas e um pouco otimistas: as regras foram escolhidas olhando parte delas.
- A memória e a velocidade na RTX 5070 não foram medidas.

## 9. Em que pé está
| Parte | Implementado | Teste automático | Benchmark público | Validado na RTX 5070 e no FFXII |
| --- | --- | --- | --- | --- |
| Hashes, finais, grupos, tabelas e materiais do pacote | Sim | Sim, arquivos próprios | Não se aplica | Não |
| Um só classificador, também com modelos visuais | Sim | Sim | Não se aplica | Não |
| Amostra e precisão | Sim | Sim | Não se aplica | **Não: depende dos seus rótulos** |
| DINOv2, DINOv3 e SigLIP 2 | Sim | Sim, com um modelo de mentira; DINOv2 small real no Windows hospedado | Sim, no processador ([BENCHMARK.md](BENCHMARK.md), 50) | DINOv2 e DINOv3 small rodaram em 9.128 imagens (52). **O acerto não foi medido** |
| Vetores guardados, retomada e repetidas | Sim | Sim | Não se aplica | Não |
| Aprender com poucas figuras | Sim | Sim | Sim | Não |
| Qwen3-VL | Sim | Sim, com um servidor de mentira | Sim, o 4B real, no processador (51): só sugere | Não |
| Memória e velocidade na placa | Sim: FP16, lote que diminui se faltar memória, um modelo por vez | Só a lógica | Não | Sim: 1.207 e 1.289 imagens por segundo, pico de 366 e 298 MB (52). Falta o tempo das outras etapas (6y) |

Os testes automáticos provam que as peças trabalham juntas. Só a sequência 6w, em [TESTES_REAIS.md](TESTES_REAIS.md), diz quanto disso acerta no seu jogo.
