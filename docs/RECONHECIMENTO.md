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
| Pixels, formato e vetores | Sim | Não | Não, e a saída diz `looked_at_pixels: false` |
| Suas correções anteriores e palavras ensinadas | Sim | **Não** | **Sim** |
| Outros mapas do mesmo material | Sim | **Não** | **Sim** |
| Tabelas do jogo que dão o nome original das compartilhadas | Não existia | Não existia | **Sim, nos dois** |
| Materiais dos modelos: qual textura é usada como cor | Não | **Não** | **Sim, nos dois** |
| O que o objeto é, pelos modelos que usam a textura | Só com `--models` | **Não** | **Sim, nos dois** |
| Modelo que olha a imagem (SigLIP 2) | Só com `--look` | Não | Igual: só quando pedido |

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

## 8. Reconhecimento visual: o que existe
Nada foi baixado nem instalado. Nenhuma fonte mede texturas de jogo pequenas e comprimidas.

| Opção | O que se sabe | Licença | Avaliação |
| --- | --- | --- | --- |
| SigLIP 2 base, já integrado | Aqui, só pedra e madeira, um terço das texturas ([BENCHMARK.md](BENCHMARK.md), 40). Em outro teste de materiais, um SigLIP 2 acertou 33,5% ([Φeat](https://arxiv.org/abs/2511.11270)) | [Apache-2.0](https://huggingface.co/google/siglip2-so400m-patch14-384) | Manter como a voz mais fraca |
| DINOv2 com os seus rótulos | Base do melhor resultado de [um estudo de 2026](https://arxiv.org/html/2603.17390): de 64% a 92% conforme o teste, contra 38% a 81% do CLIP | [Apache-2.0](https://github.com/facebookresearch/dinov2/blob/main/LICENSE) | **Primeiro a testar**, com a amostra rotulada como prova |
| DINOv3 com os seus rótulos | 66,9%, contra 39,9% do CLIP, no mesmo teste do Φeat, que usa imagens sintéticas | [Própria, com condições](https://ai.meta.com/resources/models-and-libraries/dinov3-license) | Segundo |
| Modelo que conversa sobre imagens (Qwen3-VL 4B ou 8B) | Nenhuma medida de materiais encontrada | Apache-2.0, segundo [um guia](https://codersera.com/blog/qwen3-vl-4b-vs-qwen3-vl-8b-benchmarks-vram-guide/) | Só se os outros falharem: lento para 33 mil |

No teste mais difícil, o melhor ainda erra um terço. Por isso um modelo visual só pode sugerir material, nunca decidir o tipo de mapa. O passo certo é rotular a amostra primeiro: sem ela não há como saber se um modelo ajuda.

## 9. Em que pé está
| Parte | Implementado | Teste automático | Validado no FFXII real |
| --- | --- | --- | --- |
| Hashes, finais e grupos | Sim | Sim, arquivos próprios | Não |
| Tabelas e materiais do pacote | Sim | Sim, arquivos próprios | Não |
| Um só classificador | Sim | Sim | Não |
| Amostra e precisão | Sim | Sim | **Não: depende dos seus rótulos** |
| Mapa incerto sem modelo de cor | Sim | Sim | Não |
