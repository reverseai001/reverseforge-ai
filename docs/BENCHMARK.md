# Medição do motor e pilotos da issue #29

Trabalho em andamento desde 29/12/2026. Os números saíram de execuções reais em Linux x86-64, com 4 processadores e o Ghidra 12.2. Nenhum jogo, conta ou GPU foi usado. O que ainda não foi medido está marcado.

## Método
- **Programas:** Lua 5.4.7, cJSON 1.7.18, tinyxml2 10.0.0 e zlib 1.3.1, em um commit fixo (`benchmarks/programs.json`), compilados aqui em O0, O2 e O3, com e sem símbolos, sem a tabela de desenrolamento (`O2-bare`), para Windows e, desde a seção 5, para ARM64. Programas, perguntas e casos foram gravados no commit `adbbbab`, antes da primeira medida.
- **lz4 1.9.4 e pugixml 1.14** entraram só depois da mudança no motor, para saber se ela não serve apenas aos outros quatro.
- **Verdade:** símbolos, relocações do ligador e DWARF de um programa gêmeo com o mesmo código, conferido por hash. O motor nunca recebe esse gêmeo.
- **Medidas:** funções, chamadas, ponteiros, variáveis, tabelas, parâmetros, estruturas; pacotes de contexto para perguntas fixas; pseudo-C recolocado no fonte, compilado e executado com os casos; tempo, processador e memória.

```bash
bash scripts/install-ghidra.sh                                   # precisa de um JDK 25
python3 -m venv ENV && ENV/bin/pip install pyelftools            # e gcc, clang, git, mingw-w64
PYTHONPATH=. ENV/bin/python scripts/bench-engine.py GHIDRA --work PASTA --stages find,query --out medida.json
PYTHONPATH=. ENV/bin/python scripts/bench-engine.py GHIDRA --work PASTA --programs cjson --builds O0,O2 --stages compile
PYTHONPATH=. ENV/bin/python scripts/bench-match.py GHIDRA --work PASTA --out pares.json
```
Use uma `PASTA` fora do repositório. As análises ficam guardadas por versão do motor; a primeira vez leva uns 10 minutos.

## 1. Linha de base, 5.1.0
Completa em `benchmarks/results/5.1.0.json` e `unseen-5.1.0.json`.

| Medida | Com símbolos | Sem símbolos, Linux |
| --- | --- | --- |
| Funções encontradas, quatro programas | 100% | 60 a 78% |
| Funções encontradas, lz4 e pugixml | não medido | 32 a 50% |
| Precisão das funções | 100% | 99,8 a 100% |
| Chamadas encontradas | 75 a 95% | 56 a 77% |
| Estruturas com a disposição certa | todas | quase nenhuma |

- Nos programas de Windows sem símbolos, 99,3 a 99,8% das funções já eram encontradas.
- Pseudo-C que compila: 57 a 91%. Das funções que os casos alcançam, 78 a 96% se comportam igual (cJSON, Lua e zlib, O0 e O2).
- Perguntas: o pacote traz 37 a 94% das funções necessárias, em 14 a 31 kB. Tokens são estimados por bytes ÷ 3, não medidos.
- Custo: 11 a 64 s e 480 a 1373 MiB por programa; Lua O0, 165 s e 2269 MiB.

## 2. Mudança 1: inícios de função e listas completas (commit `8342f7b`, medida no `be16ee0`)
Medição completa das 30 compilações: `benchmarks/results/engine-cycle-1.json`.
O Ghidra não cria uma função que ninguém chama, mas o ELF sem símbolos guarda o início dela na tabela `.eh_frame`. O motor agora a lê. Sem a tabela, procura código inteiro entre funções conhecidas e marca o achado como suposição (`found_by: gap`). Variáveis na pilha não gastam mais o limite de referências, e um salto para outra função conta como chamada.

| Programa sem símbolos | Funções antes → depois | Chamadas antes → depois |
| --- | --- | --- |
| cJSON O2 | 69,8 → 100% | 72,8 → 100% |
| zlib O2 | 65,4 → 100% | 71,7 → 100% |
| tinyxml2 O2 | 63,8 → 100% | 61,6 → 100% |
| cJSON, sem a tabela | 78,1 → 100% | 77,2 → 100% |
| zlib, sem a tabela | 69,9 → 100% | 76,8 → 100% |
| Lua O2 | 75,6 → 100% | 63,4 → 98,7% |
| Lua, sem a tabela | 78,0 → 99,7% | 66,0 → 98,5% |
| **lz4 O2, não visto antes** | 45,9 → 100% | 54,8 → 100% |
| **lz4 O3, não visto antes** | 43,0 → 100% | 49,0 → 100% |
| **lz4, sem a tabela, não visto antes** | 49,7 → 100% | 62,4 → 100% |
| **pugixml O2, não visto antes** | 37,3 → 100% | 50,5 → 98,6% |
| **pugixml O3, não visto antes** | 32,3 → 100% | 44,3 → 98,8% |

A precisão das funções ficou entre 99,2 e 100%; a das chamadas, entre 99,3 e 100%. Tempo e memória ficaram parecidos em quase todos, já com as assinaturas da mudança 2; pugixml O2 e O3 e lz4 O2, sem símbolos, levaram de 44 a 80% mais tempo.

**Perguntas, sem ganho geral:** na Lua sem símbolos o recall subiu (60 → 75%, 65 → 80%, 37 → 53%), com pacotes 7 a 11 kB maiores. Em zlib O3 caiu de 71 para 65% e em tinyxml2 O3 de 56 para 50%. Nos outros programas sem símbolos ficou igual.

**Sem melhora:** estruturas sem símbolos, e as funções em tabelas do zlib (3 de 9), que o ajuste para linhas que começam com números não resolveu. O pseudo-C foi medido de novo na seção 7.

## 3. Mudança 2: as mesmas funções em dois programas (commit `be16ee0`)
`match-runs REFERENCIA ANALISE --authorized [--named PASTA_NOVA]` compara duas análises pela assinatura do BSim, textos e chamadas. Com `--named`, grava uma cópia com os nomes conhecidos, marcados como inferidos; a análise original não muda.

Os nomes certos saem dos símbolos, que o comparador não vê. BinDiff 8: todos os pares dele / só os de similaridade e confiança a partir de 0,5.

| De → para | ReverseForge: certas / erradas | BinDiff: certas / erradas |
| --- | --- | --- |
| Lua O2 → O2 sem a tabela (688) | 687 / 0 | 676 / 5 · 674 / 4 |
| Lua O2 → O3 (619) | 582 / 16 | 540 / 78 · 481 / 16 |
| zlib O2 → O3 (127) | 116 / 0 | 107 / 10 · 101 / 0 |
| tinyxml2 O2 → O3 (276) | 231 / 1 | 185 / 70 · 169 / 17 |
| cJSON O2 → O3 (108) | 73 / 3 | 67 / 39 · 57 / 6 |
| cJSON O0 → O2 (119) | 40 / 1 | 15 / 52 · 2 / 1 |
| **zlib 1.2.11 → 1.3.1, O2 (128)** | 121 / 0 | 124 / 1 · 120 / 0 |
| **lz4 1.9.2 → 1.9.4, O2 (147), não visto antes** | 103 / 2 | não medido |
| **lz4 O2 → O3 (149), não visto antes** | 106 / 3 | não medido |
| **pugixml 1.11 → 1.14, O2 (453), não visto antes** | 445 / 1 | não medido |
| **pugixml O2 → O3 (437), não visto antes** | 343 / 4 | não medido |
| zlib → Lua, sem relação | 0 / 1 | 0 / 97 · 0 / 9 |
| zlib → cJSON, sem relação | 0 / 0 | 0 / 53 · 0 / 8 |
| Lua → zlib, sem relação | 0 / 1 | 0 / 91 · 0 / 11 |
| tinyxml2 → pugixml, sem relação | 0 / 1 | não medido |
| pugixml → tinyxml2, sem relação | 1 / 2 (uma função da biblioteca C++ está nos dois) | não medido |

O destino está sempre sem símbolos; os pares completos estão em `benchmarks/results/engine-cycle-1-pairs.json`. Medidos de novo com o motor do fim do ciclo (`engine-cycle-2-pairs.json`), os pares mudaram pouco: lz4 1.9.2 → 1.9.4 foi a 110 certas e lz4 O2 → O3 a 112, com os mesmos erros; nenhum outro mudou mais de 5. O BinDiff acha um pouco mais entre as duas versões do zlib. **Ainda não medido:** o BinDiff nos programas não vistos. Limites: uma função embutida em outra não tem par, e funções pequenas parecidas podem ser trocadas.

## 4. Pilotos da issue #29
Rodaram isolados, fora do repositório, só com os programas acima. Os scripts estão em `benchmarks/pilots/`, como registro: os caminhos são da sessão em que rodaram.

| Ferramenta | O que rodou de verdade | Resultado | Decisão proposta |
| --- | --- | --- | --- |
| Ghidra BSim 12.2 (Apache-2.0) | Assinaturas de 14 programas; pares pela fórmula do BSim | Sozinho, 11 a 60% das funções entre programas aparentados e quase nenhum erro; 2% de O0 para O2 | **Integrar.** Feito em `RFSign.java` e `match.py` |
| BinDiff 8 + BinExport `77c09ad` (Apache-2.0) | BinExport compilado aqui para o Ghidra 12.2; 10 pares | Tabela acima | **Utilizar externamente**, como comparação. O BinExport oficial para Ghidra é o da versão 11.0.3 |
| Ghidra Bridge 0.2.0, `faaf053` (MIT) | Exportação completa de 3 programas | Traz P-code, CFG e assembly. Mais chamadas que a 5.1.0 em C++ (98,9 contra 93,4%), menos no cJSON (69,4 contra 72,8%); não traz ponteiros nem tabelas de funções; nenhuma das 14 vtables; 7 a 12 vezes mais bytes | **Adaptar conceitos:** P-code e CFG, por função e com limite |
| REA 7.2.0, `ab4a829` (MIT) | Lista, decompilação completa e consulta de uma função no cJSON sem símbolos | 89 das 126 funções (5.1.0: 90). O leitor separado da tabela de desenrolamento mostra 120. Uma função: 18 s e 252 kB | **Utilizar externamente** |
| GhidrAssistMCP 3.4.0, `f4e073c` (MIT) | Compilado para o Ghidra 12.2 e iniciado sem janela; respondeu a consultas | 103 ferramentas, muitas delas de edição; só as descrições têm 141 kB | **Utilizar externamente** |
| ReAgent 0.4.0, `d12cea3` (MIT) | `plan` e `evidence`, sem modelo, sobre o Ghidra Bridge | 17 funções em 4,8 s e 226 kB. `reverse` e `parity` não rodaram | **Em aberto.** Estudar a ordem por dependências e o limite por alvo |
| DecompileBench, `2c6eaa8` (sem licença) | Só o método publicado | Compilação e comportamento medidos separadamente | **Adaptar conceitos.** Nenhum código copiado |

## 5. Estruturas e classes em programas sem símbolos
`structures.py` infere campos pelos deslocamentos usados a partir de um ponteiro, dentro de uma função e pelas chamadas. `classes.py` lê o RTTI. Conferidos contra o DWARF, que o motor não vê. "Campo exato": mesmo lugar e mesmo tamanho.

| Programa sem símbolos, O2 | Tipos encontrados | Campos exatos | Campos errados | Campos do tipo que apareceram |
| --- | --- | --- | --- | --- |
| cJSON | 4 de 4 | 76% | 0 de 45 | 82% |
| zlib | 7 de 8 | 73% (86%) | 71 de 454 (6) | 59% (62%) |
| Lua | 29 de 33 | 92% | 55 de 1090 | 67% |
| tinyxml2 | 15 de 16 | 80% | 5 de 421 | 48% |

- **Zlib, entre parênteses:** o parâmetro é declarado como `gzFile_s`, um tipo público de 24 bytes, mas o ponteiro mostra uma estrutura interna de 240. Conferidos contra ela, os campos "errados" caem de 71 para 6. O primeiro número é o da medida automática. Os 5 a 10 campos errados do lz4 também estão em tipos públicos que escondem a estrutura; isso não foi conferido.
- **Independentes, O2 sem símbolos:** lz4 com 11 de 15 tipos e 81% de campos exatos; pugixml com 28 de 30 e 82%.
- O resto dos campos cobre vários campos pequenos de uma vez ou só parte de um; 52 dos 86 inexatos do tinyxml2 saem marcados como duvidosos; no zlib só 18 de 122 e na Lua 6 de 88. Ou seja, a falta de marca não garante o campo.
- **Um tipo sai em vários pedaços** (4 a 6,5 por tipo): o motor não sabe que dois ponteiros mostram o mesmo tipo. O tamanho total quase nunca é conhecido, e os nomes nunca são.
- **Classes C++ do tinyxml2, O2 sem símbolos:** 16 de 16 classes, 12 de 12 heranças e 173 de 173 funções virtuais, nenhuma errada. Só o RTTI do GCC foi medido; sem RTTI, ou com o compilador da Microsoft, nada foi medido.

## 6. Bibliotecas conhecidas
`library-make` grava uma referência feita de um programa com símbolos; `library-find` procura as funções dela em outro programa. Medido com `scripts/bench-library.py`: dois programas nossos que embutem zlib e cJSON, ou LZ4, compilados de vários modos e sem símbolos. A referência vem de outro programa, feito com GCC O2. Números em `benchmarks/results/library-2.json`.

| Programa | zlib 1.3.1 + cJSON: certas de quantas, erradas | zlib 1.2.11 | LZ4, não visto antes |
| --- | --- | --- | --- |
| GCC O2, como a referência | 151 de 220, 0 | 97 de 126, 0 | 98 de 156, 0 |
| GCC O1 | 98 de 219, 0 | 75 de 125, 0 | 49 de 154, 1 |
| GCC O3 | 99 de 209, 0 | 78 de 121, 0 | 69 de 148, 2 |
| GCC Os | 82 de 219, 0 | 74 de 125, 1 | 44 de 154, 4 |
| Clang O2 | 58 de 208, 0 | 57 de 117, 0 | 23 de 146, 2 |

- **Falsos positivos:** em seis programas que não têm a biblioteca (Lua, tinyxml2, pugixml, lz4, cJSON, zlib), nenhuma biblioteca foi dada como presente e nenhuma função recebeu nome.
- **O que falta:** com Os e Clang a cJSON não foi reconhecida; o zlib foi. Fora do mesmo compilador e nível, mais da metade das funções costuma ficar sem nome.
- **Erros:** quase todos entre funções irmãs da mesma biblioteca, como `LZ4_decompress_safe` e `LZ4_decompress_safe_withSmallPrefix`.
- **Custo:** 0,1 a 2,4 s por programa, depois da análise do Ghidra. Uma referência tem de 23 a 620 kB.

## 7. Pseudo-C: compilar e fazer o mesmo são duas medidas
`pseudo.py` escreve cada função como um arquivo C que se basta. A etapa `swap` de `bench-engine.py` responde a duas perguntas separadas:
1. **Compila?** GCC 13, GCC 14 e Clang 18, um arquivo por função. A tabela mostra o GCC 13; o GCC 14 deu os mesmos totais, menos na Lua O3 (4 funções), e o Clang recusou até 4 funções a mais por compilação.
2. **Faz o mesmo?** A função compilada entra no lugar da original no programa em execução, e os casos fixos rodam de novo. Só conta uma função que os casos alcançam. Mesma saída nos casos não prova que ela é igual em tudo.

Cada função traz as próprias ressalvas. A pior falha é a **silenciosa**: a saída muda e nenhuma ressalva avisava.

Números do motor atual, em `benchmarks/results/engine-cycle-3.json`:

| Programa | Compilam: como o Ghidra escreve → agora, de | Mesma saída, das alcançadas | Sem ressalva: mesma saída, de | Silenciosas |
| --- | --- | --- | --- | --- |
| **lz4 O2, sem símbolos, independente** | 118 → 157, 161 | 34 de 39 | 29 de 29 | 0 |
| **lz4 O3, sem símbolos, independente** | 95 → 147, 153 | 25 de 31 | 20 de 20 | 0 |
| **pugixml O2, sem símbolos, independente** | 309 → 532, 534 | 67 de 71 | 51 de 51 | 0 |
| **pugixml O3, sem símbolos, independente** | 246 → 516, 519 | 63 de 66 | 46 de 47 | 1 |
| **pugixml O2, com símbolos, independente** | 4 → 355, 509 | 30 de 39 | 22 de 22 | 0 |
| **pugixml O0, com símbolos, independente** | 2 → 563, 809 | 156 de 174 | 147 de 148 | 1 |
| Lua O2, sem símbolos | 471 → 694, 696 | 436 de 453 | 314 de 314 | 0 |
| Lua O2, com símbolos | 3 → 689, 692 | 427 de 448 | 337 de 337 | 0 |
| Lua O0, com símbolos | 17 → 1078, 1078 | 736 de 743 | 657 de 658 | 1 |
| tinyxml2 O2, sem símbolos | 140 → 288, 288 | 132 de 136 | 72 de 72 | 0 |
| tinyxml2 O2, com símbolos | 0 → 279, 279 | 118 de 137 | 59 de 59 | 0 |
| tinyxml2 O0, com símbolos | 1 → 398, 399 | 271 de 286 | 247 de 247 | 0 |
| cJSON O2, sem símbolos | 55 → 121, 121 | 77 de 81 | 71 de 71 | 0 |
| zlib O2, sem símbolos | 88 → 137, 137 | 85 de 88 | 74 de 74 | 0 |
| zlib O2, com símbolos | 3 → 133, 133 | 81 de 84 | 73 de 73 | 0 |
| zlib O0, com símbolos | 5 → 155, 155 | 101 de 103 | 98 de 98 | 0 |

- **Prova independente, lz4 e pugixml, 9 compilações:** 86,5% das funções compilam, 515 das 568 alcançadas dão a mesma saída (91%), e 448 das 451 sem ressalva (99,3%). Eles nunca guiaram uma correção, mas foram medidos três vezes; na primeira foram 85%, 507 de 561 e 441 de 448. A última rodada quase não mudou nada neles: 4 funções a mais compilam, 2 delas são alcançadas pelos casos, e as duas mudam a saída, com ressalva. Quatro das sete falhas silenciosas da primeira vez eram do medidor (`malloc` e `free`), que foi corrigido.
- **Programas que guiaram as correções, 19 compilações:** 99,8% compilam (6357 de 6368; antes da última rodada, 6312), 3898 de 4050 dão a mesma saída (96%), e 3085 de 3086 sem ressalva. A primeira medida está em `pseudo-first-sight.json`: 97,4%, 3619 de 3958 e 3113 de 3160. Parte da melhora das funções sem ressalva vem de avisar mais.
- **Só compilação, porque não rodam aqui:** Windows, 1052 de 1061; ARM64, 529 de 534.
- **O "zlib 84/88 (95%)" da sessão anterior** foi reproduzido e hoje é 85 de 88.

- **A última rodada**, guiada só por zlib, tinyxml2, Lua e cJSON com símbolos: uma estrutura pequena tratada como número em um registrador, um tipo do programa com o nome `code`, que o Ghidra também usa, variáveis estáticas dentro de uma função e tipos que contêm um ao outro. A troca no programa real mostrou o que só compilar não mostra: `inflate_table` compilava e errava em silêncio, porque um laço termina onde começa o vetor vizinho na pilha. O C não promete essa ordem; agora isso é uma ressalva.

**Limites conhecidos**
- **C++ com símbolos é o ponto fraco:** 30% das funções do pugixml ainda não compilam.
- Funções cujo texto passa de 64 KiB são cortadas e não têm arquivo.
- Às vezes o próprio Ghidra perde uma gravação na memória (`dumpSize` da Lua), e nada avisa.
- Restam três falhas silenciosas: `LZ4F_compressFrame`, e no pugixml `first` e uma função sem nome no O3.

## 8. O que mudou entre duas versões
`changes.py` só chama uma função de igual quando o código de máquina é o mesmo e leva aos mesmos lugares. Conferido contra o ligador por `scripts/bench-changes.py`; números em `benchmarks/results/changes-1.json`.

| De → para (sem símbolos) | Iguais achadas | Ditas iguais sem ser | Em aberto | Texto a ler de novo |
| --- | --- | --- | --- | --- |
| zlib 1.2.11 → 1.3.1 | 54 de 57 | 0 | 0 | 292 → 225 kB |
| **lz4 1.9.2 → 1.9.4** | 53 de 68 | 0 | 0 | 641 → 617 kB |
| **pugixml 1.11 → 1.14** | 306 de 350 | 1 | 11 | 807 → 551 kB |
| Lua O2 → a mesma, sem símbolos | 645 de 692 | 0 | 0 | 867 → 142 kB |
| zlib O2 → O3 | 66 de 73 | 0 | 0 | 413 → 355 kB |
| cJSON O2 → O3 | 45 de 49 | 0 | 0 | 201 → 178 kB |

- **O único erro** é um bloco de tratamento de erro que o Ghidra divide em pedaços: o pedaço comparado é mesmo igual, mas a função do compilador é maior.
- **Em aberto:** só diferem no que vem depois de um texto vazio, e a verdade do ligador não diz se aquilo pertence ao texto.
- Entre versões distantes o ganho é pequeno, porque quase tudo mudou. Custo: 0,3 a 1,5 s.
- Importar uma análise no índice leva cerca de 1 ms por função; o Ghidra leva de 16 a 194 s. Por isso o ganho está no que os agentes não releem, não na importação.

## 9. Ciclo completo: tempo, memória e perguntas
33 compilações, com 4 processadores. Comparado à 5.1.0:
- **Funções e chamadas:** 99,3 a 100% das funções e 97,2 a 100% das chamadas, também sem símbolos e em ARM64, como na seção 2. A precisão das chamadas é de 99,3 a 100%.
- **Custo, medido à parte:** os dois motores nos mesmos arquivos, um de cada vez, duas rodadas, sem nenhuma outra tarefa (`scripts/bench-time.py`, `clean-time-2.json`; a tabela da seção 10 traz os tempos do ciclo, com duas análises ao mesmo tempo).

| O2 sem símbolos | Segundos, 5.1.0 → agora | Memória, MiB | Resultado em disco, kB |
| --- | --- | --- | --- |
| cJSON | 13,2 → 15,1 | 574 → 488 | 244 → 734 |
| zlib | 16,2 → 19,9 | 580 → 610 | 420 → 1413 |
| tinyxml2 | 15,8 → 18,4 | 584 → 564 | 432 → 1387 |
| Lua | 40,6 → 52,2 | 1094 → 1008 | 1395 → 4784 |
| **lz4** | 22,2 → 25,4 | 748 → 718 | 702 → 2397 |
| **pugixml** | 26,3 → 34,0 | 664 → 668 | 1116 → 3843 |

  **O motor está de 14 a 29% mais lento que a 5.1.0**, e grava cerca de três vezes mais dados: encontra mais funções e guarda a evidência de cada uma. A memória quase não mudou.
  Antes, a Lua custava 60% a mais (`clean-time.json`, código anterior): das quatro releituras depois de corrigir assinaturas, cada uma lia de novo a mesma função enorme. Agora uma função com mais de 8192 bytes só é relida uma vez, no fim, e o excesso da Lua caiu para 29%. Nas 48 compilações comparadas, só 6 mudaram, em 58 funções ao todo; na Lua O2 sem símbolos, `luaV_execute` ficou com os 2 parâmetros do código-fonte.
- **A análise em etapas não mudou o resultado comum:** o código do `d160e72` contra o do `d939418`, repetidos nos mesmos arquivos. Em 10 compilações de lz4 e pugixml, duas vezes por código, nenhuma diferença (`repeat-b.json`). Das três compilações que tinham diferido em uma função, três vezes por código (`repeat-a.json`): Lua O2 e zlib O0 não diferiram em nenhum par, e a causa daquela única vez **não é conhecida**; na Lua O2-bare o próprio Ghidra varia, porque o mesmo código difere dele mesmo nas mesmas duas funções.
- **Perguntas:** com a 5.1.0 e com a seção 2, o pacote perdia funções por três motivos: uma função enorme ocupava tudo, só a primeira de várias iguais era usada, e palavras espalhadas em duas funções não achavam nada. Agora uma função longa entra só com as linhas em volta do que foi perguntado, até quatro funções começam o pacote, e o mais perto vem primeiro (`questions-2.json`).

| Programas | Funções necessárias no pacote | Delas, inteiras | Sem resposta | Pacote médio |
| --- | --- | --- | --- | --- |
| Lua, cJSON, tinyxml2 e zlib, que guiaram a mudança | 241 → 303 de 368 (65 → 82%) | 224 → 260 | 6 → 1 de 150 | 24,4 → 28,0 kB |
| **lz4 e pugixml, perguntas gravadas antes da mudança** | 76 → 115 de 147 (52 → 78%) | 73 → 98 | 7 → 0 de 64 | 20,8 → 23,8 kB |

  As perguntas do lz4 e do pugixml entraram no commit `cae1724`, antes da mudança, e foram medidas uma vez. **Piorou** a Lua de Windows (75 → 60%), porque a biblioteca do compilador usa o mesmo texto, e a leitura do zlib perde uma função pequena. Uma função "não inteira" traz só parte das linhas: ela pode não bastar.
- **Limite:** o pacote hoje sai pela linha de comando (`knowledge-pack`). Pelo MCP, os agentes usam `search` e `show`; eles ganham a busca nova, mas não o pacote.
- **Com nomes trazidos por `match-runs`** (medido antes dessa mudança): quem pergunta pelo nome da função passa de 0% para 71% do necessário em zlib, e de 15 para 70% na Lua. Em tinyxml2 O3 o pacote comum piorou (50 para 38%).
- **Índice:** importar 1246 funções leva 0,28 s (antes 0,34) e um pacote por busca 0,39 s (antes 0,45), com o mesmo conteúdo.
- **Respostas de um modelo real não foram medidas:** gastariam a conta do dono. Estes números dizem só se a evidência certa chega ao agente.

## 10. Todas as compilações, antes e agora
Feito por `scripts/bench-table.py` a partir de `benchmarks/results`. "Antes" é a 5.1.0; um traço diz que aquilo não foi medido nela. Em negrito, os programas independentes, que nunca guiaram uma correção do motor.

**Falsos positivos, reunidos**

| O que o motor afirma | Errado, de quantos | Onde |
| --- | --- | --- |
| Aqui começa uma função | 4 de 10939 | esta seção |
| Esta função chama aquela | 28 de 27507 | esta seção |
| Esta biblioteca está no programa | 0 em 6 programas sem ela | seção 6 |
| Esta função é a da biblioteca | 0 a 4 por programa, até 150 nomes | seção 6 |
| Estas duas são a mesma função | 0 a 3% na maioria dos pares; 2 em 3 entre tinyxml2 e pugixml | seção 3 |
| Esta função não mudou | 1 de 1813, e 11 em aberto | seção 8 |
| Este campo existe | 0 a 24%; o pior é o zlib, pela medida automática, e depois a Lua O0 e o pugixml O2 | seção 5 |
| Este pseudo-C não tem ressalva | 4 de 3537 mudam a saída | seção 7 |

### Funções e chamadas

| Compilação | Funções achadas, % | Funções a mais | Chamadas achadas, % | Chamadas a mais |
| --- | --- | --- | --- | --- |
| cjson O0 | 100,0 → 100,0 | 0 → 0 | 82,8 → 100,0 | 0 → 0 |
| cjson O2 | 100,0 → 100,0 | 0 → 0 | 86,9 → 100,0 | 0 → 0 |
| cjson O2-bare | 78,1 → 100,0 | 0 → 0 | 77,2 → 100,0 | 0 → 0 |
| cjson O2-stripped | 69,8 → 100,0 | 0 → 0 | 72,8 → 100,0 | 0 → 0 |
| cjson O3-stripped | 64,5 → 100,0 | 0 → 0 | 66,3 → 100,0 | 0 → 0 |
| cjson windows-O2-stripped | 99,3 → 99,3 | 1 → 1 | – → – | – → – |
| cjson arm64-O2-stripped | – → 100,0 | – → 0 | – → 100,0 | – → 0 |
| lua O0 | 100,0 → 100,0 | 0 → 0 | 94,8 → 100,0 | 0 → 0 |
| lua O2 | 100,0 → 100,0 | 0 → 0 | 95,1 → 100,0 | 0 → 0 |
| lua O2-bare | 78,0 → 99,7 | 1 → 1 | 66,0 → 98,5 | 2 → 3 |
| lua O2-stripped | 75,6 → 100,0 | 0 → 0 | 63,4 → 98,7 | 2 → 0 |
| lua O3-stripped | 71,3 → 100,0 | 0 → 0 | 56,5 → 98,7 | 2 → 0 |
| lua windows-O2-stripped | 99,8 → 99,8 | 1 → 1 | – → – | – → – |
| tinyxml2 O0 | 100,0 → 100,0 | 0 → 0 | 90,5 → 98,0 | 0 → 0 |
| tinyxml2 O2 | 100,0 → 100,0 | 0 → 0 | 93,4 → 98,9 | 0 → 0 |
| tinyxml2 O2-stripped | 63,8 → 100,0 | 0 → 0 | 61,6 → 100,0 | 0 → 0 |
| tinyxml2 O3-stripped | 65,0 → 100,0 | 0 → 0 | 58,8 → 100,0 | 0 → 0 |
| zlib O0 | 100,0 → 100,0 | 0 → 0 | 75,3 → 100,0 | 0 → 0 |
| zlib O2 | 100,0 → 100,0 | 0 → 0 | 85,5 → 100,0 | 0 → 0 |
| zlib O2-bare | 69,9 → 100,0 | 0 → 1 | 76,8 → 100,0 | 0 → 0 |
| zlib O2-stripped | 65,4 → 100,0 | 0 → 0 | 71,7 → 100,0 | 0 → 0 |
| zlib O3-stripped | 59,8 → 100,0 | 0 → 0 | 68,9 → 100,0 | 0 → 0 |
| zlib arm64-O2-stripped | – → 100,0 | – → 0 | – → 100,0 | – → 0 |
| **lz4 O0** | – → 100,0 | – → 0 | – → 100,0 | – → 0 |
| **lz4 O2** | – → 100,0 | – → 0 | – → 100,0 | – → 0 |
| **lz4 O2-bare** | 49,7 → 100,0 | 0 → 0 | 62,4 → 100,0 | 0 → 0 |
| **lz4 O2-stripped** | 45,9 → 100,0 | 0 → 0 | 54,8 → 100,0 | 0 → 0 |
| **lz4 O3-stripped** | 43,0 → 100,0 | 0 → 0 | 49,0 → 100,0 | 0 → 0 |
| **lz4 arm64-O2-stripped** | – → 100,0 | – → 0 | – → 100,0 | – → 0 |
| **pugixml O0** | – → 100,0 | – → 0 | – → 97,8 | – → 8 |
| **pugixml O2** | – → 100,0 | – → 0 | – → 97,2 | – → 5 |
| **pugixml O2-stripped** | 37,3 → 100,0 | 0 → 0 | 50,5 → 98,6 | 4 → 5 |
| **pugixml O3-stripped** | 32,3 → 100,0 | 0 → 0 | 44,3 → 98,8 | 11 → 7 |

### Pseudo-C

| Compilação | Funções | Compilam: Ghidra → primeira medida → agora | Mesma saída: primeira medida → agora | Sem ressalva (silenciosas): primeira medida → agora |
| --- | --- | --- | --- | --- |
| cjson O0 | 153 | 10 → 153 → 153 | 116 de 116 → 116 de 116 | 103 (0) → 113 (0) |
| cjson O2 | 117 | 2 → 116 → 117 | 73 de 76 → 73 de 77 | 58 (0) → 57 (0) |
| cjson O2-bare | 121 | 55 → 120 → 121 | 77 de 81 → 77 de 81 | 69 (0) → 71 (0) |
| cjson O2-stripped | 121 | 55 → 120 → 121 | 77 de 81 → 77 de 81 | 69 (0) → 71 (0) |
| cjson O3-stripped | 112 | 37 → 111 → 112 | 66 de 70 → 66 de 70 | 57 (0) → 59 (0) |
| cjson windows-O2-stripped | 234 | 84 → 228 → 231 | não roda aqui | – |
| cjson arm64-O2-stripped | 162 | 73 → 162 → 162 | não roda aqui | – |
| lua O0 | 1078 | 17 → 1068 → 1078 | 716 de 734 → 736 de 743 | 715 (11) → 658 (1) |
| lua O2 | 692 | 3 → 649 → 689 | 386 de 418 → 427 de 448 | 374 (12) → 337 (0) |
| lua O2-bare | 693 | 472 → 691 → 691 | 434 de 452 → 436 de 452 | 368 (6) → 316 (0) |
| lua O2-stripped | 696 | 472 → 694 → 694 | 434 de 453 → 436 de 453 | 356 (6) → 314 (0) |
| lua O3-stripped | 633 | 415 → 627 → 631 | 379 de 395 → 384 de 398 | 320 (7) → 267 (0) |
| lua windows-O2-stripped | 827 | 481 → 818 → 821 | não roda aqui | – |
| tinyxml2 O0 | 399 | 1 → 355 → 398 | 137 de 261 → 271 de 286 | 119 (4) → 247 (0) |
| tinyxml2 O2 | 279 | 0 → 257 → 279 | 58 de 129 → 118 de 137 | 34 (0) → 59 (0) |
| tinyxml2 O2-stripped | 288 | 140 → 288 → 288 | 132 de 136 → 132 de 136 | 78 (0) → 72 (0) |
| tinyxml2 O3-stripped | 292 | 114 → 292 → 292 | 122 de 131 → 122 de 131 | 63 (0) → 61 (0) |
| zlib O0 | 155 | 5 → 130 → 155 | 90 de 92 → 101 de 103 | 89 (1) → 98 (0) |
| zlib O2 | 133 | 3 → 129 → 133 | 79 de 81 → 81 de 84 | 69 (0) → 73 (0) |
| zlib O2-bare | 138 | 88 → 137 → 137 | 85 de 88 → 85 de 88 | 76 (0) → 74 (0) |
| zlib O2-stripped | 137 | 88 → 137 → 137 | 85 de 88 → 85 de 88 | 76 (0) → 74 (0) |
| zlib O3-stripped | 131 | 76 → 129 → 131 | 73 de 76 → 75 de 78 | 67 (0) → 65 (0) |
| zlib arm64-O2-stripped | 183 | 97 → 182 → 182 | não roda aqui | – |
| **lz4 O0** | 207 | 33 → 205 → 206 | 75 de 75 → 76 de 76 | 75 (0) → 76 (0) |
| **lz4 O2** | 157 | 37 → 143 → 144 | 30 de 32 → 30 de 33 | 29 (1) → 29 (1) |
| **lz4 O2-bare** | 161 | 118 → 155 → 157 | 34 de 37 → 34 de 39 | 29 (0) → 29 (0) |
| **lz4 O2-stripped** | 161 | 118 → 155 → 157 | 34 de 37 → 34 de 39 | 29 (0) → 29 (0) |
| **lz4 O3-stripped** | 153 | 95 → 145 → 147 | 25 de 29 → 25 de 31 | 20 (0) → 20 (0) |
| **lz4 arm64-O2-stripped** | 189 | 128 → 185 → 185 | não roda aqui | – |
| **pugixml O0** | 809 | 2 → 542 → 563 | 153 de 177 → 156 de 174 | 146 (1) → 148 (1) |
| **pugixml O2** | 509 | 4 → 342 → 355 | 30 de 39 → 30 de 39 | 22 (0) → 22 (0) |
| **pugixml O2-stripped** | 534 | 309 → 531 → 532 | 65 de 70 → 67 de 71 | 51 (2) → 51 (0) |
| **pugixml O3-stripped** | 519 | 246 → 515 → 516 | 61 de 65 → 63 de 66 | 47 (3) → 47 (1) |

### Custo e perguntas

| Compilação | Segundos | MiB | Funções necessárias no pacote, %: 5.1.0 → ciclo → agora | Inteiras, %: ciclo → agora | Pacote, kB: ciclo → agora |
| --- | --- | --- | --- | --- | --- |
| cjson O0 | 18,6 → 20,5 | 519 → 497 | 81,2 → 87,5 → 93,8 | 87,5 → 93,8 | 21,3 → 21,5 |
| cjson O2 | 16,1 → 17,4 | 496 → 455 | 60,0 → 60,0 → 60,0 | 60,0 → 60,0 | 23,1 → 24,2 |
| cjson O2-bare | 17,0 → 16,0 | 483 → 551 | 60,0 → 60,0 → 70,0 | 60,0 → 60,0 | 19,4 → 22,4 |
| cjson O2-stripped | 11,3 → 16,2 | 540 → 605 | 60,0 → 60,0 → 70,0 | 60,0 → 60,0 | 19,4 → 22,4 |
| cjson O3-stripped | 17,7 → 16,9 | 607 → 539 | 62,5 → 62,5 → 75,0 | 62,5 → 75,0 | 22,7 → 26,0 |
| cjson windows-O2-stripped | 29,3 → 32,9 | 929 → 796 | 55,6 → 55,6 → 55,6 | 55,6 → 55,6 | 22,1 → 28,7 |
| cjson arm64-O2-stripped | – → 15,2 | – → 720 | – → 60,0 → 70,0 | 60,0 → 60,0 | 20,0 → 23,3 |
| lua O0 | 164,5 → 152,0 | 2269 → 2196 | 60,7 → 60,7 → 92,9 | 60,7 → 89,3 | 25,6 → 30,0 |
| lua O2 | 50,3 → 62,1 | 1118 → 1285 | 70,0 → 70,0 → 100,0 | 70,0 → 90,0 | 22,1 → 31,6 |
| lua O2-bare | 34,7 → 58,8 | 820 → 1132 | 65,0 → 80,0 → 85,0 | 80,0 → 75,0 | 29,3 → 31,8 |
| lua O2-stripped | 42,8 → 51,2 | 1147 → 1117 | 60,0 → 75,0 → 85,0 | 75,0 → 75,0 | 30,2 → 31,7 |
| lua O3-stripped | 54,8 → 84,6 | 1001 → 1162 | 36,8 → 52,6 → 84,2 | 52,6 → 73,7 | 26,6 → 31,7 |
| lua windows-O2-stripped | 63,8 → 76,5 | 1373 → 1181 | 75,0 → 75,0 → 60,0 | 75,0 → 55,0 | 30,5 → 31,8 |
| tinyxml2 O0 | 23,6 → 30,3 | 497 → 573 | 94,1 → 94,1 → 94,1 | 94,1 → 94,1 | 19,8 → 20,0 |
| tinyxml2 O2 | 23,2 → 25,8 | 574 → 666 | 50,0 → 50,0 → 62,5 | 43,8 → 56,2 | 16,6 → 19,6 |
| tinyxml2 O2-stripped | 17,3 → 19,0 | 480 → 713 | 43,8 → 43,8 → 68,8 | 43,8 → 62,5 | 27,3 → 27,5 |
| tinyxml2 O3-stripped | 19,2 → 31,8 | 636 → 668 | 56,2 → 50,0 → 56,2 | 50,0 → 50,0 | 23,2 → 24,8 |
| zlib O0 | 26,5 → 39,7 | 575 → 607 | 66,7 → 72,2 → 94,4 | 55,6 → 72,2 | 27,7 → 30,3 |
| zlib O2 | 23,0 → 33,4 | 521 → 573 | 70,6 → 70,6 → 100,0 | 52,9 → 70,6 | 27,6 → 30,5 |
| zlib O2-bare | 18,1 → 33,4 | 559 → 690 | 70,6 → 70,6 → 88,2 | 52,9 → 64,7 | 27,7 → 31,8 |
| zlib O2-stripped | 18,9 → 22,5 | 540 → 674 | 70,6 → 70,6 → 94,1 | 58,8 → 64,7 | 25,6 → 31,7 |
| zlib O3-stripped | 18,8 → 29,5 | 676 → 578 | 70,6 → 64,7 → 94,1 | 52,9 → 64,7 | 23,8 → 31,8 |
| zlib arm64-O2-stripped | – → 25,2 | – → 854 | – → 41,2 → 88,2 | 23,5 → 64,7 | 23,3 → 31,7 |
| **lz4 O0** | – → 253,4 | – → 1170 | – → 20,0 → 66,7 | 20,0 → 53,3 | 9,5 → 18,7 |
| **lz4 O2** | – → 70,9 | – → 769 | – → 26,7 → 66,7 | 26,7 → 66,7 | 9,5 → 18,5 |
| **lz4 O2-bare** | 20,5 → 39,7 | 726 → 762 | – → 73,3 → 93,3 | 73,3 → 86,7 | 19,2 → 18,6 |
| **lz4 O2-stripped** | 18,9 → 29,3 | 755 → 639 | – → 73,3 → 93,3 | 73,3 → 86,7 | 19,2 → 18,6 |
| **lz4 O3-stripped** | 29,8 → 59,0 | 813 → 759 | – → 64,3 → 92,9 | 64,3 → 85,7 | 21,2 → 19,1 |
| **lz4 arm64-O2-stripped** | – → 35,7 | – → 748 | – → 66,7 → 93,3 | 66,7 → 86,7 | 14,6 → 19,6 |
| **pugixml O0** | – → 48,4 | – → 778 | – → 68,2 → 68,2 | 68,2 → 63,6 | 29,0 → 30,8 |
| **pugixml O2** | – → 54,3 | – → 759 | – → 33,3 → 41,7 | 16,7 → 16,7 | 23,3 → 27,4 |
| **pugixml O2-stripped** | 23,8 → 52,1 | 734 → 736 | – → 41,7 → 91,7 | 33,3 → 58,3 | 27,4 → 31,0 |
| **pugixml O3-stripped** | 25,6 → 64,5 | 674 → 794 | – → 33,3 → 75,0 | 33,3 → 50,0 | 30,3 → 31,7 |

Os segundos e a memória desta tabela foram medidos com outras medições ao lado, por isso são maiores que com a máquina livre; veja a seção 9.

## 11. Analisar um programa grande em etapas
Uma análise lê até 5000 funções. Antes, pedir mais era analisar tudo de novo. Agora `decompile --project PASTA` guarda o projeto do Ghidra, e `--after ANÁLISE` lê as próximas funções sem repetir a análise dele. A execução nova traz as antigas também, até 20000. Uma função antiga é lida de novo quando uma nova diz mais sobre a assinatura dela.

Conferido com o Ghidra real: a mesma análise de uma vez e em etapas pequenas, de propósito o pior caso (`scripts/verify-continue.py` repete a ideia com um programa original, também no GitHub).

| O2 sem símbolos | Etapas | Mesmas funções, referências e assembly | Pseudo-C diferente |
| --- | --- | --- | --- |
| cJSON | 3 de até 60 | 162 de 162 | 0 |
| tinyxml2 | 3 de até 150 | 357 de 357 | 0 |
| zlib | 3 de até 80 | 196 de 196 | 5 |
| Lua | 3 de até 300 | 856 de 856 | 60 |

- **O que muda:** a assinatura de algumas funções. O motor a corrige pelo que quem chama diz, e em etapas ele ouve menos vozes de uma vez. Na Lua são 7% das funções, quase sempre o tamanho de um parâmetro; algumas ficam piores. Etapas maiores mudam menos.
- **Tempo:** com outras medições ao lado, a Lua levou 59 + 37 + 19 s em três etapas e 88 s de uma vez. O ganho é não repetir a análise, não é ser mais rápido no total. O projeto guardado ocupa de 2 a 7 MiB nesses programas.
- **Programas grandes, com as etapas da tarefa da janela** (1000, depois 2500 por vez), em uma máquina com 4 processadores e outros testes ao lado:

| Programa, sem símbolos salvo indicação | Tamanho | Segundos por etapa | Funções | Memória, maior processo |
| --- | --- | --- | --- | --- |
| SQLite 3.45 | 1,5 MB | 131 + 82 | 2925, todas | 1,1 GB |
| SQLite 3.51 (com símbolos) | 1,8 MB | 92 + 131 | 2716, todas; 1 falhou | 1,0 GB |
| libstdc++ 6.0.33 | 2,6 MB | 76 + 36 + 49 | 6000; há mais. 7 falharam | 1,1 GB |
| Python 3.12 | 8 MB | não terminou a primeira em 30 min | — | 11,7 GB ao todo |

- **Por isso a tarefa lê agora até 6000 funções sem pedir** (antes 1000), em até três etapas, se o programa tem até 64 MiB. O que já foi lido fica quando o tempo da tarefa acaba. Um arquivo maior continua com 1000, porque as etapas pedem mais disco. Na janela, **Até onde foi → Ler o resto do programa** pede mais, até 20000.
- **Limite que continua:** um programa como o Python 3.12 não coube na tarefa comum. O tempo é da análise do Ghidra, não do ReverseForge, e a máquina estava ocupada.

### Comparar, indexar e perguntar em um programa grande
- **`match-runs`, SQLite 3.45 contra 3.51** (2925 e 2716 funções, compiladores diferentes): 5,7 s e 131 MiB. Com 6000 contra 6000 (a libstdc++ com ela mesma): 6,4 s e 140 MiB. O tempo não é um problema nesse tamanho. Acima de 6000 não foi medido.
- **Acertos:** 892 funções têm um nome que está nos dois programas. Com esses nomes escondidos da comparação, 564 pares foram certos, 72 errados e 256 ficaram sem par: 89% dos pares propostos estão certos, e 63% das funções foram achadas. A assinatura errou 1 em 154; os errados vêm quase todos de `calls`. Um nome repetido no mesmo programa conta como erro, então o número real pode ser um pouco melhor.
- **O que mudou entre as duas:** 10,8 s e 243 MiB. Com outro compilador, quase tudo aparece como mudado (1909 mudadas, 458 novas, 867 tiradas, 6 iguais). A lista serve para versões feitas do mesmo jeito, não para comparar duas distribuições.
- **Índice:** 2925 funções entram em 1,2 s. Depois de uma etapa nova, só o que mudou é trocado, em tempo parecido.
- **Contexto:** o pseudo-C inteiro do SQLite 3.51 tem 6,3 MB, algo como 2 milhões de tokens. Um pacote para uma pergunta tem de 16 a 32 kB (5 a 10 mil tokens) e sai em 1,5 a 2 s.
- **Perguntas escritas como frase:** a busca exigia também “how”, “is”, “the” e “and”, e uma frase quase nunca achava nada. Agora, se nenhuma função tem todas as palavras, as que só ligam a frase não contam, em inglês e português.

| Perguntas em frase, pacote de 32 kB | Funções necessárias no pacote | Sem resposta |
| --- | --- | --- |
| Lua e zlib | 1 → 17 de 46 | 13 → 6 de 14 |
| **lz4 e pugixml, medidos uma vez, sem ajuste** | 0 → 5 de 37 | 13 → 3 de 13 |

  Com palavras escolhidas, o resultado não mudou: 37 de 46 e 15 de 37. **Uma frase continua muito pior que boas palavras-chave**, porque a busca não conhece sinônimos. Quem pergunta por um agente ganha com a busca feita por ele, em palavras do código. Repetir: etapa `ask` de `scripts/bench-engine.py`. Dados: `sentences-1.json`.

## 12. Memória ao ampliar uma textura
O Studio anunciava sempre 4 GB de RAM e 3 GB de placa. No teste do dono, uma imagem de 512 para 1024 com o modelo usou 8,7 GB de RAM e 6,7 GB de placa. Medido em 29/12/2026, um processo por caso, com imagens geradas e um processador de 4 núcleos (Pillow 13, NumPy 2.3.5, PyTorch 2.8.0 sem placa). “Antes” é o programa carregado, sem imagem.

| Caso | Antes | Pico | Tempo |
| --- | --- | --- | --- |
| Lanczos, cor 256 ×2, PNG | 48 MiB | 59 MiB | 0,1 s |
| Lanczos, cor 1024 ×2, PNG | 52 MiB | 202 MiB | 1,2 s |
| Lanczos, cor 2048 ×2, PNG | 73 MiB | 671 MiB | 8,7 s |
| Lanczos, cor 2048 ×4, PNG, com transparência | 62 MiB | 2506 MiB | 24 s |
| Lanczos, normal 2048 ×4, PNG | 73 MiB | 3216 MiB | 18 s |
| Lanczos, cor 1024 ×4, BC1 | 52 MiB | 1143 MiB | 5,3 s |
| Lanczos, normal 1024 ×4, BC5 | 52 MiB | 1106 MiB | 24 s |
| Lanczos, cor 2048 ×4, BC7, com transparência | 61 MiB | **4480 MiB** | 84 s |
| Caminho do modelo, com uma rede falsa, cor 2048 ×4, PNG, com transparência | 61 MiB | 3707 MiB | 25 s |
| Caminho do modelo, com uma rede falsa, recorte 1024 ×4, BC7, com transparência | 49 MiB | 1635 MiB | 51 s |
| Real-ESRGAN x4plus real no processador, 128 ×4 | 490 MiB | 831 MiB | 5,4 s |
| Real-ESRGAN x4plus real no processador, 384 ×2 | 489 MiB | 1035 MiB | 85 s |
| Real-ESRGAN na RTX 5070 do dono, 512 ×2 | — | 8,7 GB de RAM, 6,7 GB de placa | 6,9 s |

- **O tamanho do resultado decide.** O pico cresce com os pixels da maior imagem de saída: 50 bytes por pixel com Lanczos em PNG, 72 em DDS, 62 com o modelo em PNG e 100 em DDS. Um resultado de 8192 × 8192 em BC7 passa dos 4 GB que eram anunciados.
- **O que mudou** (`forecast.py`): a página Texturas mostra a previsão da maior imagem escolhida. Se este computador já terminou uma tarefa com o mesmo modelo e o mesmo aparelho, vale o que ela usou; se não, vale a conta acima, e a janela diz que é estimativa. Falta de memória livre é avisada antes.
- **Limite:** o número da placa vem de **uma** tarefa do dono. Nenhuma placa foi usada aqui. Um recorte 2048 ×4 em BC7 pelo caminho do modelo não terminou em 90 s.

## 13. Mapa rápido de um programa nativo
`quickmap.py` acha onde as funções começam, quem chama quem e que textos cada uma usa, **sem escrever código**. Lê primeiro as tabelas do próprio programa (desenrolamento, símbolos, exportações, relocações) e depois as chamadas. O Capstone só traduz bytes em instruções. É a tarefa `map`, e o resultado entra no mesmo índice que os agentes já consultam. Feito por `scripts/bench-map.py`, com a verdade do ligador; primeira medição em `benchmarks/results/map-1.json`, código entregue em `map-2.json`.

O algoritmo foi fixado no commit `781531e`, **antes** de medir os programas independentes, em negrito. Cada célula traz funções achadas / funções certas, em %.

**Esta tabela compara só uma tarefa: onde as funções começam.** O Ghidra, no mesmo tempo, também escreve o código, os tipos e o fluxo de dados; os segundos dele não são o preço da mesma coisa. Qualidade de código está nas seções 7 e 15.

| Sem símbolos | Mapa rápido | Rizin 0.9.1 `aaa` | Ghidra, motor atual | Segundos: mapa, Rizin, Ghidra |
| --- | --- | --- | --- | --- |
| lua O2 | 100,0 / 100,0 | — | 100,0 / 100,0 | 1,6, —, 85,9 |
| lua O3 | 100,0 / 100,0 | — | — | 1,6, —, — |
| cjson O2 | 100,0 / 100,0 | — | 100,0 / 100,0 | 0,6, —, 36,1 |
| cjson O3 | 100,0 / 100,0 | — | — | 0,5, —, — |
| zlib O2 | 100,0 / 100,0 | — | 100,0 / 100,0 | 0,5, —, 31,0 |
| zlib O3 | 100,0 / 100,0 | — | — | 0,4, —, — |
| tinyxml2 O2 | 100,0 / 100,0 | — | 100,0 / 100,0 | 0,4, —, 27,2 |
| tinyxml2 O3 | 100,0 / 100,0 | — | — | 0,5, —, — |
| **lz4 O2** | 100,0 / 100,0 | 36,3 / 100,0 | 100,0 / 100,0 | 0,4, 3,8, 39,8 |
| **lz4 O3** | 100,0 / 100,0 | 33,6 / 100,0 | — | 0,4, 4,5, — |
| **pugixml O2** | 100,0 / 100,0 | 30,7 / 100,0 | 100,0 / 100,0 | 0,4, 4,8, 53,2 |
| **pugixml O3** | 100,0 / 100,0 | 26,3 / 100,0 | — | 0,5, 6,1, — |

- **Chamadas:** 100 / 100% nas compilações O2 e O3 comuns de todos os programas, no x64. Na compilação sem tabela de desenrolamento (O2-bare), de 97,8 a 98,2% nos programas que guiaram e **90,1 / 97,5%** no lz4, onde também só 91,1% das funções aparecem.
- **ARM64 no Linux:** 100 / 100% em cJSON, zlib e **lz4**. A primeira leitura do lz4 terminou em erro, por uma forma de instrução que o código não conhecia. O erro foi corrigido e só então o lz4 foi medido; nenhuma regra mudou.
- **Windows:** no x64, 99,7 / 99,8% na Lua e 99,3 / 99,3% no cJSON. Em 32 bits, sem tabela, 97,6 / 95,3%, 95,1 / 99,3% e **87,1 / 96,5%** no lz4: é o ponto fraco. As chamadas não foram conferidas no Windows.
- **Programa grande:** `python3.12`, de 8 MB: 11.423 funções em 4,2 s e 111 MB de memória. O Rizin levou 88 s e deu 4.310 (medido à parte, sem arquivo de resultado); o Ghidra não tinha terminado em 30 minutos (seção 11). **Aqui não há verdade para conferir**, então o número de funções não é uma nota.
- **Dados danificados:** 1.648 arquivos com bytes trocados ou cortados terminaram em leitura ou em recusa com motivo, sem nenhuma queda.
- **O Rizin foi usado com as opções comuns**, sem receber os inícios de função de fora. Outra configuração pode ir melhor.
- **Limites:** só compiladores GNU; o Visual C++ não foi medido. O mapa não segue chamadas por ponteiro e não substitui a decompilação. Os segundos são de uma rodada nesta VM; os da Lua, cJSON, zlib e tinyxml2 foram tomados com quatro medições ao mesmo tempo.
- **Decisão:** usar o Capstone como biblioteca para a triagem. Isto **não descarta o Rizin**: perder em achar inícios no x64 não diz nada do que ele acrescenta em outro processador ou como segunda opinião. Isso está medido na seção 15.

## 14. Pacote de evidências para agentes: vale a pena?
`scripts/bench-pack.py`, com as 37 perguntas fixas em seis programas O2 sem símbolos (`pack-1.json`). **Nenhum modelo participou:** cada caminho segue regras fixas, e os tamanhos são de JSON.

| Caminho | Chamadas | Bytes lidos | Funções necessárias encontradas |
| --- | --- | --- | --- |
| Pacote inteiro (`knowledge-pack`) | 1 | 27.265 | 84% |
| `search` e depois `show`, em ordem, até os mesmos bytes | 14,1 | 28.750 | 86% |
| `search` e `show` só do que a pergunta precisa (o melhor caso possível) | 3,4 | 6.971 | 100% |

- O pacote **não traz mais evidência** pelos mesmos bytes; só economiza chamadas. Um agente que escolhe bem lê até quatro vezes menos.
- O perfil econômico corta cada resposta em 8 kB, e o equilibrado em 24 kB: o pacote médio não caberia.
- **Decisão:** não oferecer o pacote pelo MCP agora. Só uma medição com um agente real mudaria isso, e ela gasta a cota do dono.
- Uma primeira versão deste teste lia o campo errado e dava vantagem falsa ao pacote (56% contra 84%). Foi corrigida antes de qualquer decisão.

## 15. Cinco medidas, vários leitores
Ferramentas de profundidades diferentes não disputam a mesma nota. Cada pergunta tem a sua medida:

| Medida | Pergunta | Onde |
| --- | --- | --- |
| Velocidade | Quanto custa **a mesma tarefa**? | Seções 9, 11 e 13 |
| Cobertura | Quanto do que existe foi achado? | Seções 2, 10 e 13, primeiro número |
| Precisão | Quanto do que foi dito está certo? | Seções 2, 10 e 13, segundo número |
| Decompilação | O código compila, com os parâmetros certos? | Seção 7 e abaixo |
| Comportamento | O código **faz o mesmo** que o original? | Seção 7 e abaixo |

A regra que escolhe o leitor está em `readers.py` e em [ARQUITETURA.md](ARQUITETURA.md), seção 3b.

### Validação cruzada: o que vale a concordância
`scripts/bench-crosscheck.py`, 13 compilações, Ghidra e mapa rápido no mesmo programa, com a verdade do ligador (`crosscheck-1.json`). Os dois têm motores independentes.

| Certos / ditos | Os dois | Só o Ghidra | Só o mapa |
| --- | --- | --- | --- |
| Inícios de função | **4.340 / 4.343** (99,9%) | 100 / 139 (72%) | 18 / 70 (26%) |
| Chamadas | **6.531 / 6.531** (100%) | 6 / 8 | 58 / 79 (73%) |

- Quando os dois dizem o mesmo, quase sempre está certo. Quando só um diz, é dúvida: por isso `show` avisa, com os dois lados, e nada é apagado.
- Cada um acha o que o outro perde. No **lz4** sem tabelas, o Ghidra acrescenta 14 funções; no de 32 bits do Windows, 37. O mapa acha 58 chamadas certas que o Ghidra não lista.

### Segunda ferramenta em outros processadores
`scripts/bench-second.py`, programas Linux sem símbolos, funções certas de todas as que existem (`second-1.json`). O mapa rápido recusa os três.

| Processador | Ghidra | Rizin `aaa` | Os dois juntos | Do que só o Rizin acha, certo |
| --- | --- | --- | --- | --- |
| ARM de 32 bits | 794 / 1.124 (71%) | 790 (70%) | **913 (81%)** | 119 / 218 (55%) |
| MIPS | 893 / 1.106 (81%) | 697 (63%) | 898 (81%) | 5 / 26 |
| PowerPC | 1.102 / 1.102 (100%) | 674 (61%) | 1.102 | 0 / 372 |

- **O Rizin tem um lugar:** segunda opinião em ARM de 32 bits. Só metade do que ele acrescenta está certa, então entra como dúvida e nunca como fato. Em MIPS e PowerPC ele quase não acrescenta.
- **Concordar não basta sempre:** no PowerPC, os dois apontaram os mesmos 827 inícios e só 690 estavam certos. A concordância de 99,9% da tabela anterior vale para x86 e x64.
- **Decisão:** candidato, não dependência. Vira tarefa quando houver um programa real desse tipo (`second-reader-arm` no roadmap).

### Decompilação e comportamento: Ghidra e rz-ghidra
`scripts/bench-decompile.py`: as mesmas 1.069 funções de quatro programas O2, sem tipos, com os mesmos inícios (`decompile-1.json`). Ghidra 12.2 pelo motor; Rizin 0.9.1 com rz-ghidra 0.9.0.

| | Ghidra | rz-ghidra |
| --- | --- | --- |
| Número de parâmetros certo | **1.010 / 1.050** (96%) | 818 / 1.050 (78%) |
| Compila sem mudança | **328 / 522** (63%) | 231 / 522 (44%) |
| Faz o mesmo que o original | **138 / 159** | 88 / 112 |
| Pico de memória | 532 a 1.568 MiB | **70 a 190 MiB** |
| 20 funções pedidas, máquina livre (à parte, sem arquivo de resultado) | 25 a 30 s | **cerca de 11 s** |

- “Faz o mesmo” só pode ser perguntado do que compila e é chamado pelos casos de teste; por isso os totais diferem. Contadas por função: 79 iguais nos dois, 59 só no Ghidra, 9 só no rz-ghidra.
- **Não é uma segunda testemunha.** O rz-ghidra usa o descompilador do próprio Ghidra. A diferença vem da análise em volta: tipos, assinaturas e convenções.
- **Falha:** com informação de depuração (DWARF), o rz-ghidra 0.9.0 caiu em 50 de 80 funções do cJSON, por um tipo de função sem retorno (visto à parte). Sem ela, não caiu nesta medição.
- **Licença:** LGPL-3.0-or-later, publicado só como código-fonte. Seria um programa separado, nunca parte do motor.
- **Decisão:** o Ghidra continua sendo o descompilador. O rz-ghidra só faz sentido onde não cabe o Java ou a memória do Ghidra.

### Só as funções escolhidas
`scripts/bench-spots.py`: 40 funções escolhidas pelo mapa, lidas sozinhas (com os inícios que o mapa deu) e, para comparar, as mesmas 40 dentro da análise do programa inteiro (`spots-1.json`).

| Programa | Segundos: inteiro, escolhidas | Parâmetros certos | Faz o mesmo que o original |
| --- | --- | --- | --- |
| cjson, 123 funções | 36,1 e 25,8 | 34 e 34 de 38 | 32 / 36 e 28 / 35 |
| zlib, 137 | 31,0 e 29,2 | 37 e 37 de 38 | 36 / 38 e 31 / 38 |
| **lz4**, 161 | 39,8 e 38,4 | 37 e 37 de 38 | 17 / 20 e 16 / 20 |
| lua, 700 | 85,9 e 70,9 | 32 e 31 de 34 | 27 / 33 e 24 / 33 |
| `python3.12`, 11.423, 8 MB | não terminou em 30 min; **160 s** | sem verdade | sem verdade |

- Em programa pequeno, escolher funções economiza pouco e **perde qualidade**. Por isso, até 3.000 funções, o motor analisa o programa inteiro.
- Em programa grande, é a diferença entre ter código em três minutos e não ter. O limite de 3.000 é uma escolha entre as medidas de 700 e 11.423, não um ponto medido.
- A leitura escolhida nunca substitui uma análise inteira no índice: é guardada como outro tipo de leitura.
- **Limites desta seção:** programas em C de código aberto, GCC, x64 (fora a tabela de processadores), uma rodada por tempo. Nada aqui diz que uma ferramenta é melhor em geral.

## 16. Por que o Ghidra demorava em programas grandes, e o que mudou
**Programa:** Python 3.12.8 compilado aqui (GCC, `-O3`, x64), 7,2 MB sem símbolos; a verdade vem do ligador (5.766 funções, 26.063 chamadas). `scripts/bench-large.py`, `benchmarks/results/large-1.json`. O Python do sistema (8 MB), analisado como antes, não terminou em 30 minutos.

**Causa.** Um analisador, `Decompiler Switch Analysis`, descompila de novo cada função inteira que tem um salto por tabela ainda sem destino, toda vez que aparece código novo. O laço principal do Python tem 191 desses saltos e estoura o tempo em cada tentativa. Com o limite usual de 60 s por função isso nunca acaba.

**O que foi testado**, sempre com 10 s por função na análise e o mesmo programa:

| Variante | Análise | Só os saltos | Funções achadas | Chamadas achadas | Variáveis achadas |
| --- | --- | --- | --- | --- | --- |
| Ghidra sozinho | 464 s | 320 s | 52,1% | 54,4% | 58,1% |
| Inícios vindos do mapa | 364 s | 310 s | 100% | 40,2% | 55,7% |
| Inícios e tabelas de saltos | 155 s | 26 s | 100% | 99,5% | 99,1% |
| **O mesmo, com o laço do interpretador** | **128 s** | **6 s** | **100%** | **99,98%** | **99,5%** |

- Precisão das funções e das chamadas: 99,7% ou mais em todas. A das **variáveis** é de 79% no Ghidra sozinho e 76% na escolhida: acha quase todas, e uma em quatro que aponta não é uma variável de verdade.
- As tabelas são lidas do próprio arquivo: 2.847 de 2.852 destinos, nenhum errado, em 2 s.
- **Nenhum analisador foi desligado.** No Python do sistema, desligar o de saltos dava 220 s; foi descartado porque deixa sem casos os `switch` que o mapa não lê.
- Um interpretador repete o mesmo salto em cada instrução. Dar ao Ghidra os 191 saltos com 194 destinos cada encheu 2 GB de memória. Agora o primeiro leva a tabela inteira, e cada repetido, um destino só. **Perda conhecida:** o código dessas funções mostra os saltos repetidos com um caminho.
- O laço do Python não termina em 15 s; a segunda tentativa, de 60 s, o escreve. Ele é maior que o limite de uma função, e só os primeiros 64 KB ficam.
- **O pedido inteiro, com o computador livre** (`large-3.json`): 102 s de análise e 10 min 24 s ao todo para as primeiras 5.000 funções, todas com código, com 100% de precisão nas funções e nas chamadas. Antes, 30 minutos não bastavam nem para a análise.
- **SQLite mostrou um defeito, já corrigido.** Em 1,3 MB (`large-2.json`), a primeira forma do mapa piorou a análise. O Ghidra lia o programa inteiro antes de saber que `__stack_chk_fail` nunca retorna, e depois consertava chamada por chamada. O Python não usa essa proteção e escondia o problema. Agora os trampolins das funções externas e a lista do próprio Ghidra vêm antes de tudo:

| SQLite 3.49.1, 1,3 MB | Análise | Conserto de chamadas | Funções | Chamadas achadas | Variáveis achadas | Parâmetros certos |
| --- | --- | --- | --- | --- | --- | --- |
| Ghidra sozinho | 182 s | 59 s | 100% | 98,0% | 93,7% | 89,8% |
| Mapa, primeira forma | 347 s | 263 s | 100% | 99,2% | 96,1% | 89,8% |
| **Mapa, com os trampolins antes** | **84 s; 56 s com o computador livre** | **0,05 s** | **100%** | **99,2%** | **96,1%** | **89,8%** |

  Os três primeiros tempos foram tirados com outras tarefas ao lado; valem para comparar, não como medida limpa. Uma medida anterior dizia 90,5% de parâmetros: 9 funções tinham ficado sem código, e sem elas quem as chama parecia mais certo. A precisão das chamadas não aparece porque o ligador só guarda parte delas neste programa.
- **Computador ocupado perdia funções.** O limite de 15 s por função é de relógio: com a máquina cheia, 9 funções do SQLite ficaram sem código, e não 2. Quem estoura o limite agora ganha uma segunda tentativa, de 60 s. No SQLite ela leu as 2 que faltavam: nenhuma das 2.171 ficou sem código. O pedido inteiro levou 336 s, quase todo o tempo escrevendo o código.
- **Programas pequenos não pioraram.** Os 14 do benchmark, com o motor de antes desta rodada (`8d73220`) e o de agora, mesma máquina (`small-1.json`):

| O que mudou (nos outros números, nada) | Antes | Agora |
| --- | --- | --- |
| Lua O2 e O3, chamadas achadas | 98,7% e 98,7% | 100% e 100% |
| Lua O2, parâmetros certos | 95,5% | 97,0% |
| pugixml O2 e O3, chamadas achadas | 98,6% e 98,8% | 99,3% e 99,1% |
| pugixml O2 e O3, variáveis achadas | 98,4% e 96,6% | 100% e 99,3% |
| lz4 O3, funções sem código | 3 | 0 |
| lz4 O3, parâmetros certos | 123 de 139 | 124 de 142 |
| Mesmo comportamento, cJSON O2 | 77 de 81 alcançadas | 76 de 80 |
| Mesmo comportamento, Lua O2, Lua O3 e lz4 O3 | 436, 384 e 24 | 437, 385 e 25 |

  O cJSON perdeu uma função das que os casos de teste alcançam. Tempo do pedido inteiro, um de cada vez no computador livre, sem e com o mapa: cJSON 23 e 22 s, Lua 79 e 68 s, zlib 30 e 29 s, pugixml 51 e 50 s.
- **Só em x64.** Em ARM64 e 32 bits o mapa dá os inícios, e o Ghidra procura os saltos sozinho.

### O caminho real, pela fila de tarefas
O mesmo programa, pedido como um agente pede (`large-job-1.json`). Outras tarefas rodavam junto; os tempos são um teto.

| Pedido | Tempo | Resultado |
| --- | --- | --- |
| `deep` | 15 min 28 s; as primeiras 1.000 funções em 4 min 35 s | 6.000 funções, 5.999 com código |
| `complete`, depois | 3 min 11 s | As 529 que faltavam. Continuou do projeto guardado, sem analisar de novo |
| `complete`, de novo | 0,13 s | “Já conhecido”, em 344 bytes. Nenhuma tarefa criada |

### Outro descompilador: angr
O mesmo programa e os mesmos inícios (`scripts/bench-decompile.py --angr`, `decompile-2.json`), angr 10.0.10 contra Ghidra 12.2:

| Programa (O2, com nomes) | Mesmo comportamento | Compilam | Tempo | Memória |
| --- | --- | --- | --- | --- |
| cJSON | 26 e **31** de 31 | 44 e 45 de 110 | 59 e 38 s | 251 e 641 MB |
| Lua | 36 de 49 e **49** de 59 | 81 e 99 de 134 | 414 e 134 s | 489 e 1.568 MB |
| lz4 | 11 de 16 e **20** de 21 | 81 e 106 de 151 | 250 e 82 s | 615 e 746 MB |
| zlib | 36 de 46 e **38** de 48 | 76 e 78 de 127 | 130 e 68 s | 388 e 532 MB |

Em cada par, primeiro o angr. Só ele acertou 13 funções. Fica como candidato a segunda opinião em funções escolhidas; não foi integrado. O tempo é um teto: outras análises rodavam junto.

## 17. Versão nova: o que não mudou, só pelos dois arquivos
`versions.py` diz em segundos quais funções são as mesmas, **antes** de qualquer análise. A seção 8 responde outra pergunta, com os dois programas já analisados. Verdade do ligador; o motor vê só o programa sem símbolos. `scripts/bench-versions.py`, `benchmarks/results/versions-2.json`.

| De → para (sem símbolos) | Iguais achadas | Ditas iguais sem ser | Em aberto | Funções a ler | Tempo |
| --- | --- | --- | --- | --- | --- |
| zlib 1.2.11 → 1.3.1 | 55 de 57 | 0 | 0 | 80 de 137 | 0,5 s |
| **lz4 1.9.2 → 1.9.4** | 62 de 68 | 0 | 0 | 98 de 161 | 0,6 s |
| **pugixml 1.11 → 1.14** | 316 de 362 | 0 | 11 | 183 de 512 | 1,4 s |
| Lua O2 → a mesma, sem símbolos | 696 de 696 | 0 | 0 | 2 de 700 | 2,1 s |
| Lua O2 → a mesma, sem símbolos nem tabelas | 664 de 687 | 0 | 0 | 27 de 692 | 2,0 s |
| zlib O2 → O3 | 72 de 73 | 0 | 1 | 57 de 131 | 0,5 s |
| cJSON O2 → O3 | 51 de 51 | 0 | 0 | 62 de 114 | 0,3 s |

- Em **negrito**, programas que não foram usados para ajustar as regras.
- Um erro apareceu no ajuste (zlib, `inflate_table`: uma tabela que só difere depois de 16 bytes) e mudou a regra: os dados são comparados até o próximo lugar usado, no máximo 4 KB.
- **Em aberto:** a verdade do ligador não diz se a diferença pertence à função.
- **Limites:** ELF x64, C e C++ de código aberto, GCC, programas pequenos. Nenhum programa do Windows e nenhum jogo foi comparado aqui.

## 18. Programas do compilador da Microsoft
Até aqui todos os programas de Windows vinham do GCC. A maioria dos jogos vem do Visual C++. O GitHub Actions compila os programas de código aberto (`cl` 19.52, `/O2 /MT /GR`, x64 e x86; `scripts/build-msvc.py`), e a verdade é o arquivo `.map` do ligador da Microsoft. A medida é feita aqui por `scripts/bench-msvc.py`.

**Mapa rápido, antes e depois de aprender três formas da Microsoft** (`msvc-map-1.json`, o mesmo medidor nos dois lados):

| Programa | Funções achadas, x64 / x86 | Precisão em x86, antes → agora | Chamadas achadas, x64 / x86 | Saltos por tabela lidos (x64) |
| --- | --- | --- | --- | --- |
| cJSON | 124 de 125 / 131 de 132 | 97,0 → 99,2% | 296 de 296 / 262 de 262 | 20 |
| Lua | 727 de 730 / 763 de 766 | 96,5 → 99,7% | 2.990 de 2.994 / 3.086 de 3.095 | 65 |
| lz4 | 60 de 61 / 66 de 67 | 80,5 → 100% | 146 de 146 / 154 de 154 | 14 |
| tinyxml2 (C++) | 152 de 157 / 152 de 156 | 100 → 100% | 398 de 399 / 371 de 373 | 12 |
| pugixml (C++) | 267 de 277 / 288 de 300 | 95,7 → 100% | 692 de 694 / 714 de 721 | 31 |
| **zlib** | 88 de 89 / 89 de 90 | 96,7 → 100% | 256 de 258 / 248 de 250 | 13 |
| **JsonCpp** (C++) | 350 de 370 / 378 de 401 | 98,9 → 100% | 1.416 de 1.425 / 1.366 de 1.396 | 29 |

- Em **negrito**, os que ainda não tinham guiado o ajuste. Em x64 a precisão das funções já era e continua 100% nos sete.
- **O que mudou:** as tabelas de `switch` dentro do código de 32 bits deixaram de virar funções; uma função que só aparece em uma tabela de classe é aceita em x64; os saltos por tabela da Microsoft são lidos. Antes nenhum era. Nos cinco primeiros, nenhum dos 1.613 destinos sai da sua função.
- **O que falta achar** é quase tudo função que ninguém chama nem cita, como destruidores que o compilador já copiou para dentro de quem os usa.
- **Contados à parte:** a biblioteca da Microsoft e os pedaços que o compilador separa para o caso de erro (`dtor$`, `__unwindfunclet`), que não são funções.
- **Custo:** nos dois programas x64 do GCC para Windows, um início falso a mais em cada um (99,8 → 99,7% e 99,3 → 98,9%).
- **Limites:** programas pequenos e de código aberto, uma versão do compilador, sem otimização do programa inteiro (`/GL`). Nenhum jogo.

**Ghidra, sozinho e começando com o mapa** (`msvc-2.json`; os números são de x64 / x86):

| Programa | Funções reais | Sozinho | Com o mapa | Chamadas reais | Sozinho | Com o mapa | Tabelas de classe |
| --- | --- | --- | --- | --- | --- | --- | --- |
| cJSON | 125 / 132 | 123 / 131 | 124 / 131 | 296 / 262 | 295 / 262 | 296 / 262 | 3 de 3 / 3 de 3 |
| Lua | 730 / 766 | 722 / 754 | 722 / 754 | 2994 / 3095 | 2986 / 3056 | 2986 / 3056 | 3 de 3 / 3 de 3 |
| lz4 | 61 / 67 | 60 / 66 | 60 / 66 | 146 / 154 | 144 / 153 | 144 / 153 | 3 de 3 / 3 de 3 |
| tinyxml2 (C++) | 157 / 156 | 152 / 155 | 155 / 155 | 399 / 373 | 398 / 373 | 399 / 373 | 21 de 21 / 21 de 21 |
| pugixml (C++) | 277 / 300 | 268 / 291 | 271 / 291 | 694 / 721 | 693 / 715 | 693 / 715 | 25 de 25 / 26 de 26 |
| **zlib** | 89 / 90 | 89 / 89 | 89 / 89 | 258 / 250 | 258 / 245 | 258 / 245 | 3 de 3 / 3 de 3 |
| JsonCpp (C++) | 370 / 401 | 353 / 394 | 363 / 394 | 1425 / 1396 | 1404 / 1392 | 1423 / 1392 | 41 de 41 / 46 de 46 |

- Com o mapa, nenhum programa ficou pior em funções ou chamadas achadas. A precisão das funções é de 100% em 13 dos 14 e de 99,6% na Lua de 32 bits, como no Ghidra sozinho.
- **Classes:** cada tabela de funções virtuais que o ligador lista foi achada no lugar certo, com o nome exato, e nenhuma a mais. Os nomes com `<...>` são lidos pelo Ghidra: `std::ctype<char>`, e não `.?AV?$ctype@D@std@@`.
- **Três defeitos apareceram nesta medida e foram corrigidos:** em x64 a tabela de um `switch` fica no meio do código, e o Ghidra a lia como função (11 inícios falsos na Lua), porque já tinha recebido os destinos; agora recebe também o lugar da tabela. A segunda tabela, de um byte por caso, tinha o mesmo problema. E uma função alcançada só pelo salto final de outra não estava no mapa: o Ghidra juntava as duas (15 chamadas perdidas no JsonCpp de 32 bits).
- **A regra do salto final** vale para todos: o mapa achou até 15 funções a mais por programa, nenhuma falsa, em 14 programas da Microsoft e 24 do GCC (`map-3.json`). No **lz4** sem tabelas, que nunca guiou o ajuste, foi de 143 para 147 de 157 funções e de 237 para 249 de 263 chamadas. A tabela acima, do mapa, é de antes dela.
- O JsonCpp mostrou um dos defeitos, então deixou de ser prova independente. O **zlib** continua.

## 19. Pacotes de jogos feitos por terceiros
Até aqui os pacotes eram nossos. Em 31/12/2026 foram reunidas 123 amostras de 22 repositórios públicos com licença (MIT, GPL, LGPL, Apache-2.0, BSD e 0BSD): mods de Skyrim SE, Fallout 4, Starfield, Cyberpunk 2077 e Oblivion Remastered, um projeto da Unreal 5.1 com 589 MB e os pacotes de teste do CUE4Parse e do bsa-rs. **Nenhum é de um jogo comercial instalado.** `benchmarks/samples.json`, `scripts/samples.py`, `benchmarks/results/samples-1.json`.

| Prova de terceiros | Formato | Iguais |
| --- | --- | --- |
| Conteúdo que o autor publicou ao lado do pacote | BSA e BA2 | 60 de 60 |
| Arquivos soltos no repositório do autor, pelo hash do Git | BSA e BA2 | 570 de 576 |
| A mesma lista no repak 0.2.3 / o mesmo conteúdo | PAK 11 | 1.475 de 1.475 / 40 de 40 |
| O mesmo caminho e tamanho no retoc 0.1.5 | UTOC 5 e 8 | 3.435 de 3.435 |
| A lista do autor | UTOC 8 e 10 | 1.776 de 1.776 |
| O mesmo pacote gravado sem compressão: conteúdo | PAK 12 e 15, UTOC 8 e 10 | 488 de 488 |
| A mesma lista no WolvenKit 9.1.1 | ARCHIVE 12 | 461 de 461 |
| **Classe de cada asset**, pela lista do autor | UTOC 8 e 10 | 584 de 584 |
| **Formato, tamanho e níveis de cada textura**, pela lista do autor | UTOC 8 e 10 | 168 de 168 |

- **Os 6 diferentes** são outra versão, e não erro de leitura: três scripts do CorpseCannon e um do PULSAR foram compilados de novo depois do pacote, e no Starfield o repositório guarda só um ponteiro (Git LFS) para dois arquivos.
- **O que as amostras ensinaram:** antes delas o motor não reconhecia nenhum PAK da Unreal 5.8 e 6.0 e recusava todo UTOC da 6.0. Agora abre todos os que não são criptografados.
- **19 recusas, todas certas:** 8 pacotes criptografados e 11 arquivos que o bsa-rs estragou de propósito.
- **Arquivos danificados:** 1.980 cópias com bytes trocados ou cortadas. 582 recusadas, o resto listado, nenhuma parada nem erro sem explicação; a mais lenta levou 0,09 s. Em 153 um arquivo saiu com outro conteúdo: UTOC, BSA e BA2 não guardam uma soma do conteúdo, e ninguém pode notar a troca só pelo pacote.
- **Tempo:** o UTOC de 589 MB lista 2.377 itens em 0,3 s; o conteúdo do BA2 com Zlib sai a 210 MB/s.
- **Sem outra testemunha:** o retoc não abre a versão 10 nem os dois UTOC da 5.8 divididos em partes; o repak não abre a versão 15. Nesses valem a lista do autor e o pacote sem compressão. (Corrigido depois: o repak abre a versão 12, e nos onze pacotes públicos dela concorda conosco; seção 20.)
- **Limites:** o conteúdo em Oodle não foi lido por nós; UTOC 9, 11 e 12, PAK 13 e 14, e BA2 3 (Starfield com LZ4) só têm arquivos nossos ou a descrição do formato. O maior BSA tem 3 MB, e LZ4 em BSA só apareceu nos arquivos de teste do bsa-rs. **VBF:** nenhum feito por outros foi achado.

## 20. Gravar um pacote e lembrar do que já foi lido
**Refazer o pacote de outros** só com o conteúdo e os nomes (`repack.make`), sem copiar nada do índice deles:

| Pacote público | Arquivos | Resultado |
| --- | --- | --- |
| ChairHorse, CorpseCannon e Greatchairs (Skyrim SE, MIT) | 76, 8 e 10 | **Idênticos, byte a byte** |
| Um BSA 104 e um do Morrowind, do bsa-rs | 6 e 1 | Idênticos |
| autorun-console-commands (Skyrim de 2011) | 27 | Iguais, menos 2 bytes de marcas do cabeçalho, que o autor escolhe |

- **Trocar um arquivo e voltar:** em todos os pacotes sem compressão no arquivo trocado, a volta dá o mesmo pacote, byte a byte, menos em um, feito de propósito com dois arquivos no mesmo lugar: ali o conteúdo novo vai para o fim. Onde há compressão o conteúdo é igual, mas os bytes não: cada programa comprime do seu jeito.
- **Texturas em BA2:** a divisão em partes é a mesma em todas as texturas dos pacotes públicos (BC1, BC2, BC3, BC4, BC7 e um cubo).
- **VBF:** só arquivos nossos. Sem testemunha de fora.

**PAK da Unreal** (`scripts/pilot-packs.py`, `packs-2.json`), contra o repak 0.2.3:

| O que foi gravado | Resultado |
| --- | --- |
| 1.506 arquivos nossos, versões 3, 4, 5, 7, 8 e 11, na mesma ordem de conteúdo | **Idênticos ao do repak, byte a byte**, nas seis |
| Um pacote pequeno para cada PAK público (28): até cinco arquivos, com um byte trocado | 23 gravados; o repak lista e extrai igual os 87 arquivos. Quatro têm índice criptografado e em um nada pode ser lido por nós |

- **O repak como testemunha** (`pack-check --witness`): abre 13 dos 28 PAKs públicos, versões 11 e 12, com a mesma lista e 100 de 100 conteúdos iguais. A versão 15 ele não abre, e quatro têm índice criptografado.
- **Limite:** o repak só grava até a versão 11, então os pacotes para a Unreal 5.8 e 6.0 saem nela. Nenhum motor da Unreal abriu um deles.
- **A leitura também avançou desde `packs-1.json`:** o conteúdo em LZ4 passou de 0 para 1.505 arquivos certos em cinco versões. Nenhum conteúdo errado nas duas medidas.

**Texturas da Unreal** (`scripts/pilot-unreal-textures.py`, `unreal-textures-1.json`), em todos os pacotes públicos que se podem ler, das versões 5.x e 6.0:

| Pergunta | Resultado |
| --- | --- |
| Texturas achadas | 514, contando a mesma textura em pacotes diferentes |
| Os níveis fecham de um só jeito | 394, com 654 níveis: DXT5 253, DXT1 58, BGRA8 42, BC6H 16, BC5 9, BC4 8, BC7 8 |
| O Pillow, que não é nosso, abre o DDS feito delas | 394 de 394 |
| Tirar e pôr de volta dá os mesmos bytes | 394 de 394 |
| Recusadas, com o motivo | 120: 33 cubos, listas e volumes; 71 em formatos que não são tratados; 16 virtuais |
| Imagem trocada pelo negativo dela, regravada, lida pelo repak e tirada de novo | 8 de 8 pacotes; diferença média de 1,95 em 255, da compressão BC1 |

- **As oito trocas são da mesma textura** (`T_Streaming`, com três níveis no `.ubulk`), em oito pacotes da 5.8 e da 6.0. É uma amostra pequena.
- **Unreal 4:** a forma antiga do registro de cada nível apareceu em uma amostra da 5.x e nos arquivos de teste. Até aqui nenhum pacote público da Unreal 4 tinha sido testado; quando foi, **nenhuma textura dele abriu**. O conserto e a medida nova estão na seção 35.
- **Nenhum motor da Unreal carregou o resultado.**

**Levar uma mudança para a versão seguinte** (`scripts/pilot-carry.py`, `carry-1.json`), em 32 pacotes públicos com 928 arquivos (os outros 11 são inválidos de propósito):

| A versão seguinte | Resultado |
| --- | --- |
| Outro arquivo mudou | 32 de 32 terminam com as duas mudanças e nada mais, conferido arquivo por arquivo |
| O mesmo arquivo mudou | 32 de 32 são recusadas, sem deixar resultado |

As versões seguintes foram feitas por nós a partir do pacote público. Nenhuma atualização de verdade de um jogo foi testada.

**A memória** (`scripts/bench-memory.py`, `memory-packs-1.json`), nos 104 pacotes públicos que o motor abre, 32 MB, mediana de três:

| Situação | Arquivos abertos | Tempo |
| --- | --- | --- |
| Primeira vez, memória vazia | 4.562 de 7.661 (os outros se repetem no mesmo pacote ou não podem ser lidos) | 8,7 s |
| Outra vez | 0 | 2,4 s |
| Um pacote depois do outro, com uma memória só | 3.522 | 6,0 s |
| Versão nova, um arquivo trocado (33 pacotes, 946 arquivos), com memória | 20 | 1,0 s |
| A mesma versão nova, sem memória | 935 | 1,5 s |

- **Nenhuma resposta diferente:** cada estudo vindo da memória foi comparado com uma leitura que não a consulta.
- **O ganho em tempo é modesto aqui**, porque quase todos os pacotes são pequenos e sem compressão, e ler o arquivo para saber que é o mesmo já custa. No pacote de 83 MB do piloto, a repetição levou 0,05 s contra 0,16 s. Onde há LZ4 o ganho deve ser maior, mas nenhum pacote grande com LZ4 foi medido.
- **Dois defeitos nossos apareceram na medida:** a procura de nomes em modelos COLLADA levava 7,7 s em 52 arquivos (agora 0,02 s), e uma chave era recalculada a cada arquivo (o primeiro estudo de todos caiu de 23,0 s para 8,7 s). A tabela já é de depois.
- **Um erro de leitura corrigido:** em um `.nif`, um nome de textura se perdia quando o byte seguinte, o tamanho do próximo nome, parecia uma letra.

**Em execução:** o piloto com o OpenMW está em [MODIFICACAO.md](MODIFICACAO.md).

## 21. Modelos do Skyrim e do Fallout 4 pelo Blender
`scripts/pilot-models.py`, em uma máquina do GitHub, com Blender 4.0.2 e o Nifly como leitor independente. Resultado em `benchmarks/results/models-1.json`. São 78 modelos de mods públicos e dos testes do Nifly.

| Medida | Resultado |
| --- | --- |
| Modelos lidos | 48. Os outros 30 são recusados com o motivo: 19 de versões antigas, 6 com a geometria do Skyrim de 2011, 3 do Starfield e 2 do Fallout 76 |
| Sem passar pelo Blender e sem mudança | Os mesmos bytes nos 48 |
| Idas e voltas (sem mudança, pontos movidos, vértices a mais) | 122 |
| Distância do lugar certo | Até 0,00034 unidade; no Fallout 4, até 0,0625, que é a precisão do próprio formato |
| O Nifly vê o mesmo que nós | 119 de 122. As outras 3 são de um modelo corrompido de propósito, que ele não abre |
| Imagem antes e depois, sem mudança | Diferença máxima de 0,00054 |

**O que as imagens mostraram e os números não:** malhas com esqueleto voltavam giradas. Corrigido, e a tabela é de depois. **Não provado:** nenhum jogo nem motor abriu um modelo mudado. Não há animações.

**Skyrim de 2011, na segunda medida** (`benchmarks/results/models-2.json`, mesmo piloto): os 6 modelos dessa edição agora são lidos e regravados. São 14 idas e voltas pelo Blender: o Nifly vê o mesmo que nós nas 14, e o ponto mais distante do lugar certo ficou a 0,000005 unidade. Prova independente: o mesmo modelo, publicado nas duas edições, dá os mesmos pontos, UV, faces e pesos. São poucos modelos, todos dos testes do Nifly. Lidos no total: 54.

**Peças com ossos e vértices novos** (`reverseforge/nifskin.py`; `benchmarks/results/skins-1.json` e `models-3.json`): capas, mochilas e livros de um mod público e os modelos dos testes do Nifly. Antes eram recusados.

| Medida | Resultado |
| --- | --- |
| Cada triângulo dividido em seis no Blender, com os pesos de volta | 20 modelos do mod e 11 dos testes: todos gravados. O Nifly vê os mesmos pontos, faces e pesos que nós (diferença de até 0,0003) |
| Pontos antigos com os mesmos pesos, lidos pelo Nifly nos dois arquivos | Todos, a até 0,0002. Fora da conta, os presos a mais de quatro ossos: até 16 por modelo. O jogo usa quatro |
| Cada parte do corpo com seis vezes as faces que tinha | Em todos, menos dois arquivos iguais: o Blender tirou o verso de uma face dupla. Agora a resposta avisa (`back_sides_gone`) |
| Peças públicas refeitas a partir delas mesmas | 70 de 70 com as mesmas faces em cada parte e os mesmos pesos; 17 tabelas saem com os mesmos bytes |

- **Defeito achado e corrigido:** uma capa voltava com um ponto “movido” sem ninguém mexer, porque o arredondamento passa por duas matrizes.
- **Fallout 4:** os ossos agora saem no GLB, e as faces novas entram no segmento da face antiga mais próxima. Um modelo dos testes do Nifly, com duas peças de quatro segmentos, volta com as faces de cada segmento multiplicadas por seis. Três versões de um drone público voltam sem mudança e com pontos movidos; divididas, passam do limite de 65.535 vértices do formato e são recusadas.
- **Defeito achado e corrigido:** um dos drones voltava 22 unidades fora do lugar, porque o Blender ignora o tamanho de um osso em repouso. O tamanho agora vai na matriz da pele. Os 43 modelos públicos com ossos que temos dão os mesmos pontos de antes. Um modelo que também tem movimentos guarda o tamanho no osso, então ali o risco continua.
- **Limites:** cabeças (`BSDynamicTriShape`) continuam recusadas. Segmentos divididos em outros menores, só nos testes próprios. Nas amostras, toda peça refeita tem uma só parte do corpo; duas partes, só nos testes próprios. Só um modelo do mod é do Skyrim SE; os outros desse formato vêm dos testes do Nifly. **Nenhum jogo mostrou o resultado.**

## 22. Para que serve uma textura, com o que outros projetos ensinaram
`scripts/bench-purpose.py`, resultado em `benchmarks/results/purpose-1.json`. São 2.810 texturas de nove projetos públicos. A resposta certa vem do material e fica escondida; cada projeto é julgado só com os hábitos dos outros oito.

| Só pelo nome e formato, 2.810 texturas | Tratamento certo, de todas | Certo, quando responde | Uso exato, de todas |
| --- | --- | --- | --- |
| Listas de palavras | 75,2% | 98,7% | 66,3% |
| Com o que os outros projetos ensinaram | **81,8%** | 99,0% | 68,3% |

Em 1.430 texturas de cinco desses projetos há também os pixels: 92,1% de tratamentos certos, 98,4% quando responde. **Não compare com a tabela:** é outro conjunto, e o peso dos pixels foi ajustado nesses mesmos cinco projetos.

- **O que os pixels dizem com segurança:** mapa de normais (248 reconhecidos, nenhum engano). Rugosidade, altura e oclusão não se separam pelos pixels entre autores diferentes (33% a 60%).
- **Correção:** uma medida anterior dizia que aprender levava de 39% a 77%. O ponto de partida estava errado, por um limite mal escolhido.

**O irmão com sufixo** (`scripts/bench-purpose.py family`, `benchmarks/results/purpose-2.json`). Em `porta.dds` ao lado de `porta_n.dds`, o nome sem final é a cor: 17 de 17 texturas, em quatro projetos. Nos 38 nomes de texturas dos mods públicos de Skyrim, as respostas certas sobem de 15 para 27, sem nenhuma errada; as outras 11 continuam sem resposta. São mods de **um autor só** (com vários autores, logo abaixo). Um nome sem final e sem irmão não diz nada: em um dos projetos, 89 de 92 não são cor.

**Mods de vários autores** (`scripts/bench-purpose.py authors`, `benchmarks/results/purpose-3.json`). São 499 texturas de sete autores de mods para Skyrim e Fallout 4, com licença MIT ou GPL. Cada autor é julgado só com o que os outros ensinaram. Quarenta nomes aparecem em mais de um mod, porque são texturas do próprio jogo; eles ficam **fora** desta tabela:

| 459 texturas com nome que nenhum outro mod tem | Certas | Sem resposta | Erradas |
| --- | --- | --- | --- |
| Listas de palavras | 354 (77%) | 104 | 1 |
| Com o que projetos de outras engines ensinaram | 354 (77%) | 104 | 1 |
| Com o que os outros autores de mods ensinaram | 369 (80%) | 89 | 1 |
| Com o hábito da engine: o nome sem final é a cor | **440 (96%)** | 18 | 1 |

- **O hábito é da engine, não de um projeto:** ele só vale com quatro fontes da mesma engine, e quatro em cada cinco têm de concordar. Na Unity as fontes discordam, então o motor continua calado. Nos nove projetos de antes nada mudou: 2.234 certas e 21 erradas, com ou sem ele.
- **O erro:** um modelo usa como cor uma textura chamada `..._n`. Um final curto desconhecido, como `_g` ou `_em`, não conta como nome sem final.
- **Limite:** os limiares foram escolhidos vendo estes mesmos dados. A resposta certa é o que o material diz; **nenhum jogo comercial foi lido.** Só palavras e contagens vêm com o motor, sem nome de arquivo.

## 23. O índice dos shaders da Unreal 5
`pack-shaders` no projeto público AutonomousExcavator, resultado em `benchmarks/results/shaders-1.json`: 0,6 s para 12.433 shaders em quatro bibliotecas. Cada tabela termina onde o arquivo termina, e os 5.361 shaders do projeto têm todos um dono com nome. Nenhum leitor de fora conferiu a lista. As outras amostras não têm biblioteca de shaders.

**A causa e a cobertura com o leitor de Oodle** estão em [MODIFICACAO.md](MODIFICACAO.md), "Shaders: por que quase nenhum se abria", e em `benchmarks/results/shaders-2.json`: 12.433 de 12.433 shaders reconhecidos, contra 5 peças antes.

## 24. Conteúdo em Oodle, com o `ooz` instalado por você
`scripts/samples.py`, em uma máquina Linux do GitHub, `benchmarks/results/samples-oodle-1.json`. São 24 pacotes públicos com Oodle.

| Arquivos com conteúdo | Sem o `ooz` | Com o `ooz` |
| --- | --- | --- |
| PAK | 1.186 de 1.527 | 1.527 |
| UTOC | 1.435 de 3.273 | 3.270 |
| ARCHIVE (mods de Cyberpunk) | 5 de 461 | 461 |

- **Prova:** 14 pacotes existem também sem Oodle, feitos pela mesma pessoa. O conteúdo é igual em 940 de 940 arquivos. Os arquivos do Cyberpunk não têm essa segunda versão: só se sabe que abrem.
- **Cópias estragadas de propósito:** 1.980. O motor recusou 582 e nunca caiu; em 198 mostrou outro conteúdo sem perceber, porque o formato não guarda uma soma de verificação. As outras não mudaram o que se lê.
- **Não testado:** Windows e jogos comerciais.

## 25. Defeitos de uma ampliação
`scripts/bench-upscale.py defects`, resultado em `benchmarks/results/defects-1.json`. Defeitos colocados de propósito em texturas CC0 de dois autores. Os limites foram escolhidos só com o ambientCG; o Poly Haven é a prova.

| Texturas | Ampliações limpas | Alarmes falsos | Defeitos achados pelo nome certo | Defeitos achados com qualquer nome |
| --- | --- | --- | --- | --- |
| ambientCG | 116 | 2 | 85% de 472 | 93% |
| **Poly Haven** | 128 | **0** | **97%** de 544 | 99% |

Os dois alarmes falsos são de texturas com recorte. Nenhum número diz se o resultado é bonito. Uma textura já gravada em blocos perde variações pequenas pelo formato; `packed=True` desconta isso, para não culpar a ampliação.

## 26. Qual método de ampliação, para cada tipo de textura
`scripts/bench-upscale.py methods`, resultados em `benchmarks/results/methods-*.json`. Oito materiais CC0 do ambientCG e oito do Poly Haven são reduzidos, ampliados de novo e comparados com o original. Processador, sem placa de vídeo.

**Cores em 512 pixels, como vieram e guardadas antes em BC1, como nos jogos.** Erro médio de 0 a 255; menor é melhor. ambientCG / Poly Haven:

| Método | 2×, original | 2×, **de BC1** | 4×, original | 4×, **de BC1** | Segundos por megapixel em 4× |
| --- | --- | --- | --- | --- | --- |
| Regras (Lanczos) | 3,37 / **5,68** | **4,92 / 6,96** | 4,76 / 7,94 | **6,12 / 8,88** | 0,05 |
| SwinIR-S | **3,24** / 5,72 | 5,37 / 7,97 | **4,42 / 7,86** | 6,51 / 9,64 | 6 a 8 |
| Real-ESRGAN x4plus | 4,32 / 7,59 | 5,11 / 8,10 | 6,27 / 9,35 | 7,03 / 10,04 | 11 a 14 |
| Real-ESRGAN x2plus | 5,04 / 7,80 | 5,80 / 8,11 | — | — | — |
| Real-ESRGAN general-x4v3 | — | — | 5,27 / 8,84 | 6,19 / 9,31 | 0,7 a 0,8 |

- **De uma textura já em BC1, nenhum modelo chega mais perto do original que as regras** na média dos dois autores. A vantagem do SwinIR some: ele reforça também as marcas da compressão.
- **Normais, rugosidade e altura** (`methods-ambientcg.json`, `methods-polyhaven.json`, 256 pixels): o Real-ESRGAN erra sempre mais que as regras e tem de 6 a 21 defeitos em 8 texturas; as regras têm no máximo 1. O motor já o recusa nesses tipos, e a medida confirma. O SwinIR empata ou ganha por pouco em erro, mas com defeitos.
- **O que o número não vê:** um modelo inventa detalhe que pode parecer melhor. Isso só se decide olhando, e o motor não diz que ficou melhor.
- **Decisão:** as regras continuam o padrão; o Real-ESRGAN continua opcional, só para cores; o SwinIR **não** entra. A memória do motor guarda isso, e o plano de `graphics-plan` mostra.
- **Falta:** a RTX 5070 (o comando está em [TEXTURE_UPSCALE.md](TEXTURE_UPSCALE.md)) e texturas de um jogo de verdade.

## 27. Pacotes da Unity pelo UnityPy
`scripts/pilot-unity.py`, em uma máquina do GitHub, resultado em `benchmarks/results/unity-1.json`. São dez pacotes de mods publicados com licença aberta (`benchmarks/unity.json`), de 9 autores, feitos na Unity 2019 e 2022. O [UnityPy](https://github.com/K0lb3/UnityPy) 1.25.0 (MIT) é um programa de outros. Aqui ele foi medido sozinho; a seção 28 mede o motor com ele.

| Medida | Resultado |
| --- | --- |
| Pacotes abertos e gravados de novo sem mudança | 10 de 10, com todos os 4164 objetos iguais |
| Texturas tiradas como imagem | 101 de 114. As outras 13 não guardam nenhuma imagem (visto depois, seção 28) |
| Malhas tiradas como `.obj` | 168 de 168 |
| Uma textura trocada e o pacote aberto de novo | 8 pacotes, no mesmo formato e tamanho. Nenhum outro objeto mudou |
| A marca colocada aparece | 7 de 8. A outra textura só guarda transparência, e a marca é de cor |

- **Falha achada:** quando há mipmaps, a textura nova sai sem os dois menores níveis.
- **Limites:** quem confere a troca é o próprio UnityPy, e não uma segunda ferramenta. Nenhum jogo nem a Unity abriu o resultado. Unity 6 não foi testada. A versão 1.26.2 não foi usada porque pede uma dependência sem instalação pronta.

## 28. O motor com os pacotes da Unity
Os mesmos dez pacotes da seção 27, agora por `reverseforge/unity.py`: `scripts/pilot-unity.py`, `benchmarks/results/unity-2.json`. O UnityPy abre e grava o pacote; os blocos e os níveis da textura são do motor. O [AssetStudio](https://github.com/aelurum/AssetStudio) 0.20.0 (MIT), que não participa da gravação, abre cada pacote gravado.

| Medida | Resultado |
| --- | --- |
| Texturas iguais às que o UnityPy mostra | 101 de 101. As outras 13 não guardam imagem |
| Trocas em 8 pacotes: uma marca (8) e uma textura com o dobro do lado (5) | 13 de 13, com **todos os níveis**. Antes sumiam dois |
| Outros objetos mudados | Nenhum, conferido objeto a objeto |
| O AssetStudio vê a textura trocada como o motor | 13 de 13, sem diferença |
| O AssetStudio vê as outras texturas como o motor | Todas; a maior diferença é 3 em 255, em um pacote |

- **Mapas normais:** a Unity guarda o x no canal alfa e o y no verde (9 dos 101). O motor lê essa marca e não trata a textura como cor nem como normal comum.
- **Sprites:** 18 texturas têm figuras recortadas por pixel. O tamanho delas não muda, e o motor diz por quê.
- **A textura antiga fica no pacote** quando os pixels estão em um arquivo à parte, porque outro objeto pode usá-la. O recibo diz quantos bytes.
- **Limites:** o UnityPy nasceu do código do AssetStudio, então as duas ferramentas não são de todo independentes. Uma das 101 texturas está em um formato só de leitura. **Nem a Unity nem um jogo abriu o resultado.** Unity 6, consoles e pacotes no formato antigo (`UnityWeb`, `UnityRaw`, `.assets` soltos) não foram testados.

### Malhas
As mesmas dez amostras, em `reverseforge/unity_mesh.py`. As malhas saem em GLB, passam pelo Blender 4.0.2 e voltam.

| Medida | Resultado |
| --- | --- |
| Malhas lidas | 164 de 168. As outras 4 usam a forma compactada da Unity, lida desde `ffb5dd6` (abaixo) |
| Sem mudança, voltam aos mesmos bytes | 164 de 164 |
| Pontos e faces iguais aos do UnityPy | 106 de 106. As 58 com os vértices em um arquivo à parte não foram comparadas assim |
| Pelo Blender sem mudança: “nada mudou” | 15 de 16. Na outra, uma normal de 5.348 veio diferente |
| Metade de cima movida no Blender: cada ponto no lugar certo | 16 de 16, com erro menor que um milionésimo do tamanho |
| O AssetStudio vê as 16 malhas movidas no mesmo lugar | 16 de 16; a maior distância é 0,000004 |
| Cada triângulo dividido em seis (geometria nova) | 15 de 16 gravadas; uma recusada, por ter um canal a mais. Só o nosso leitor viu estas |

- **Falha achada e corrigida:** a tolerância do NIF (0,0002) apagava em silêncio um movimento de 0,1 mm em um objeto de 1 mm. A Unity conta em metros. Agora a tolerância segue o tamanho.
- **Só com os vértices que já existem:** formas de rosto, mais de um material, canais a mais ou mais de quatro ossos por vértice.

### Malhas compactadas
Com a opção *Mesh Compression*, a Unity guarda cada número em menos bits. São 5 das 215 malhas das quinze amostras, em três pacotes (Unity 2019.4 e 2021.3), todas sem ossos. Execução 53128774127, `benchmarks/results/unity-6.json`, `reverseforge/unity_packed.py`.

| Medida | Resultado |
| --- | --- |
| Malhas lidas, agora com todas as formas | 215 de 215; sem mudança, 215 voltam aos mesmos bytes |
| Compactadas: lugares, normais, UV e faces como o UnityPy as abre | 5 de 5; maior diferença 0,00000003 |
| Compactadas pelo Blender: sem mudança, movidas, com geometria nova | 5 de 5, 5 de 5 e 5 de 5 |
| Mudadas, lidas pelo AssetStudio no pacote novo | 44 de 44 (as 5 compactadas entre elas) |

- **Volta na forma comum, não na compactada:** a malha mudada ocupa mais espaço, e o recibo diz `no_longer_packed`. É a forma em que a Unity guarda uma malha sem compactação.
- **Limites:** ossos, cores e várias UV compactadas só têm testes com arquivos nossos; na Unity 2017, com ossos, é recusada. **Nem a Unity nem um jogo abriu o resultado.**

### Malhas com ossos
`benchmarks/results/unity-5.json` (a rodada anterior é a `unity-4.json`). Cinco pacotes públicos a mais (MIT), da Unity 2018.4, 2021.3, 2022.3 e **6000.0 (Unity 6)**; quatro deles trazem 28 malhas com ossos. O esqueleto sai no GLB, e pesos pintados e vértices novos voltam.

| Medida | Resultado |
| --- | --- |
| Ossos e pesos iguais aos que o UnityPy lê | 28 de 28 |
| Sem mudança, voltam aos mesmos bytes | 28 de 28 |
| Pelo Blender sem mudança: “nada mudou” | 11 de 13. Nas outras duas, uma normal de 10.897 veio diferente |
| Pesos pintados em um de cada cinco vértices | 13 de 13 gravadas; a maior diferença do pedido é 0,018 |
| Metade de cima movida | 13 de 13 gravadas. Em duas, um ponto bem no meio ficou do outro lado do corte do teste |
| Cada triângulo dividido (geometria nova) | 10 de 13. Uma recusada por ter dois materiais, duas por canais a mais |
| O AssetStudio vê os mesmos pesos, no original e no pintado | 9 de 9; a maior diferença é 0,00001 |

- **Erro da comparação, corrigido:** na primeira rodada duas malhas pareciam diferentes até no original. Os nomes dos ossos terminam em `.001`, `.002`, e o teste os cortava de um lado só.
- Vértice com lugar para dois ossos guarda os dois mais fortes, e o recibo conta os cortados.

### Animações
Os clipes de animação (`AnimationClip`) dos mesmos pacotes, em `reverseforge/unity_move.py`: `benchmarks/results/unity-3.json`. Saem em GLB, passam pelo Blender 4.0.2 e voltam. São 10 clipes de dois autores (Unity 2019.2 e 2019.4), de 2 a 310 segundos.

| Medida | Resultado |
| --- | --- |
| Clipes que movem objetos | 7. Os outros 3 só ligam, desligam ou chamam scripts, e são recusados com o motivo |
| Sem mudança, voltam aos mesmos bytes | 7 de 7 |
| Todas as 178 curvas de lugar, giro e tamanho mudadas de propósito, lidas de novo no pacote gravado | 7 de 7 clipes como pedido: lugar a até 0,12% do tamanho, giro a até 0,003°, tamanho a até 0,05%. Fora disso, só os giros que o motor mantém (abaixo) |
| Pelo Blender sem mudança: “nada mudou” | 6 de 6. O sétimo ficou de fora por ser grande demais para o teste |
| Lugar movido no Blender | 6 de 6, com erro menor que 0,00002 |
| O AssetStudio lê os clipes originais como o motor, nos momentos das chaves | 87 de 88 linhas. A outra é um tamanho espelhado: os mesmos números, com dois sinais trocados |
| O mesmo, para giros guardados em graus | 5 de 20. O AssetStudio aplica os três eixos em outra ordem |

- **A ordem dos graus** foi decidida pelos arquivos da própria Unity: em projetos MIT públicos ela grava o mesmo giro das duas formas. A ordem do motor (z, x, y) acerta 40 de 44 pares; nenhuma outra passa de 30. Os 4 que faltam são um só objeto repetido.
- **O que o motor mantém:** o giro de um objeto enquanto ele, ou o objeto acima dele, tem tamanho zero. O Blender perde esse giro, e ninguém o vê.
- **Não comparadas com o AssetStudio:** 58 linhas que o FBX dele não trouxe com um nome único e 12 sem nenhuma chave. Ele leu só os originais, não os clipes mudados.
- **Limites:** só lugar, giro e tamanho. Cores, materiais, interruptores e scripts ficam como estão. Curvas densas e constantes só nos testes próprios. **Nem a Unity nem um jogo abriu o resultado.**

**Com mais amostras** (execução 53162206341, `benchmarks/results/unity-7.json`): 76 clipes comuns de sete autores, da Unity 2018.4 à 2022.3. Sem mudança, 76 de 76 voltam aos mesmos bytes, e 75 de 75 também depois do Blender. Um lugar movido no Blender volta certo nos 64 que têm lugares. Dentro de um objeto de tamanho zero nada tem lugar nem giro visível: ali o motor mantém os valores antigos.

### Figuras humanas (*Humanoid*)
Um clipe assim não diz o giro de nenhum osso: diz quanto cada músculo estica e por onde anda o centro do corpo. `reverseforge/unity_human.py` usa a figura (`Avatar`) do pacote para mostrar os ossos e transforma o que a pessoa mudou de novo em músculos. A conta dos músculos segue a descrição do [ShaderMotion](https://github.com/V-Sekai/shader-motion-navy-lead-ostrich) (MIT); nenhum código dele foi usado.

A amostra é o pacote `ceko/valheim-armorstand` (MIT), que traz também o arquivo do Blender do autor, com as mesmas poses.

| Medida | Resultado |
| --- | --- |
| Clipes sem mudança, mesmos bytes, direto e pelo Blender | 8 de 8 |
| Quadril, contra o arquivo do autor (5 clipes) | 2,8 a 3,7 mm de distância; giro a até 0,044° |
| Tronco, pescoço, cabeça e pernas, entre um clipe e outro | Até 0,06° |
| Direção de braços e antebraços (4 clipes) | Até 0,72° |
| Mãos | Até 0,87° |
| Quadril, tronco e cabeça mudados de propósito | 7 de 7 como pedido. O oitavo clipe só move os braços |

- **Erro achado e corrigido:** o quadril saía 5,3° torto, porque o giro do corpo é relativo ao que a figura guarda em repouso.
- **O que nenhum músculo faz** não volta: um cotovelo dobra para um lado só. O recibo diz quantos graus ficaram de fora (`no_muscle_does_this`).
- **A torção** do braço é dividida pela Unity entre braço e antebraço. Por isso o giro em torno do próprio osso difere do arquivo do autor, mesmo com a direção certa. Um ombro torcido pelo autor (1,8° e 8,4° em um clipe) se perde já na Unity.
- **Limites:** uma figura de um autor. Em `HoldLeft`, o arquivo do autor não tem chaves dos braços, então não há comparação. A parte de cada lado na torção, quando não é meio a meio, é uma suposição. Os sete clipes de `ds5678/Binoculars` só têm curvas do corpo e das mãos, sem figura no pacote: as outras curvas são editadas, e essas ficam como estão.

### Clipes antigos (*Legacy*)
`reverseforge/unity_legacy.py` lê e grava a forma antiga, com giros em quatro números, em graus ou compactados. **Só há prova com arquivos nossos:** nos pacotes públicos achamos seis clipes assim, e todos só mudam transparência (EXPERIMENTOS.md).

## 29. Modelos da Unreal, sem abrir o jogo
`scripts/pilot-unreal-models.py`, `benchmarks/results/unreal-models-1.json`, no Linux e no Windows do GitHub (`-f only=unreal`). O [CUE4Parse](https://github.com/FabianFG/CUE4Parse) 1.2.2.202612 (Apache-2.0) lê; o [marauder](https://github.com/anantoni/marauder) 1.0.0 (MIT) tira do executável, **parado**, os nomes das propriedades. Dois projetos públicos: o de teste do CUE4Parse (Unreal 5.8 e 6.0) e um simulador de escavadeira da MathWorks (Unreal 5.1, em Oodle).

| Medida | Resultado |
| --- | --- |
| Escavadeira sem a lista de nomes, que é como um jogo é publicado | **0 de 929** pacotes abertos |
| A mesma, com a lista tirada do executável (45 s, uma vez) | **929 de 929** |
| Modelos | 192, em 261 arquivos `.glb` com 793.840 triângulos |
| Triângulos iguais ao número gravado pela Unreal | 261 de 261 |
| Tamanho igual à caixa gravada pela Unreal | 192 de 192 |
| Cinco peças contra o STL original do CAD, que nada tem a ver com a Unreal | Área, volume e medidas iguais, com até 0,2% de diferença |
| O mesmo projeto guardado de seis formas (com e sem nomes; puro, Zlib, Oodle) | Os mesmos `.glb`, byte a byte, na 5.8 e na 6.0 |
| Blender 4.0.2 | Abre os 60 testados, com os mesmos triângulos |
| Pelo motor (`pack-take --as glb`) | 13 de 13 iguais ao da ferramenta sozinha. O primeiro leva 42 s; os outros, menos de 1 s |
| Contêiner cifrado, e textura pedida como modelo | Recusados, com o motivo |
| Windows | Os mesmos números, com o `ooz` compilado lá |

- **O motor só entrega o que confere:** triângulos e tamanho são comparados com os números da própria Unreal. Se um não bate, não sai arquivo.
- **O `OodleSharp`, que vem com o CUE4Parse, ficou de fora.** Ele se diz “um port da biblioteca Oodle” e não diz de qual código. No lugar entra uma peça nossa que chama o `ooz`. A biblioteca da Epic não é baixada.
- **Limites:** uma escavadeira não é um jogo comercial. Só o modelo com ossos do projeto de teste (6 vértices, 3 ossos) foi lido. **Animações não saíram:** o projeto de teste não traz o codec que elas citam, e a escavadeira não tem nenhuma. Um executável protegido não entrega a lista, e isso não é contornado. Como um modelo mudado volta: seção 30.

## 30. Modelos da Unreal de volta, em um contêiner pequeno
`scripts/pilot-unreal-back.py`, `benchmarks/results/unreal-back-1.json`, no GitHub (`-f only=unreal`). Os mesmos dois projetos públicos da seção 29. Cada modelo é mudado (mais alto, UV e normais novas), gravado em um `_P.utoc` e lido de novo por programas de outros.

| Medida | Resultado |
| --- | --- |
| Modelos da escavadeira que podem voltar | 190 de 192; os outros dois são Nanite, e a recusa diz isso |
| Devolver o `.glb` sem mudança | 190 de 190 com os mesmos bytes |
| Todos mudados em um contêiner só | 189 arquivos, 23,8 MB, gravados em 4 s |
| Lidos pelo CUE4Parse só do contêiner pequeno | 189 de 189 como pedidos; maior diferença de lugar: 0,000004 |
| Com o pacote do jogo ao lado, como o jogo escolheria | 190 de 190; vale o modelo novo |
| O tamanho gravado cabe no modelo novo | 188 de 189; o outro é uma placa sem altura, que a mudança do teste não altera |
| retoc: confere os hashes, lista e diz do que cada pacote precisa | 189 de 189 iguais ao do jogo; na 5.8, 2 de 2 |
| Pelo Blender 4.0.2, sem mexer e movendo um ponto | 40 de 40 e 40 de 40 |
| Lista de pacotes contra um contêiner de correção feito pela ferramenta da Epic (5.8 e 6.0) | Os mesmos 88 bytes |
| Projeto de teste na 5.8 e na 6.0 | 2 de 3 modelos voltam (o terceiro é Nanite), nas duas versões |
| Como uma pessoa faria: tirar um modelo e uma textura, mudar, gravar, conferir o recibo | 7 s; altura de 1,2073 para 1,4488, lida pelo CUE4Parse |

- **Dois defeitos que só este teste mostrou.** As normais iam arredondadas pelo leitor, e só 54 de 182 modelos voltavam iguais: agora vão as do próprio recurso. E, quando o centro da caixa é zero, a Unreal não o grava: o motor escrevia por cima do dado vizinho, e 21 modelos não abriam mais.
- **Limites:** nenhum motor da Unreal abriu o contêiner. Falta um modelo real com ossos e um contêiner da Unreal 4 feito por ela. O retoc 0.1.5 não conhece a versão da 6.0.

## 31. Movimentos dentro de modelos do Skyrim e do Fallout 4
`scripts/pilot-moves.py`, `benchmarks/results/moves-1.json`, no GitHub (`-f only=models`). 395 modelos diferentes de seis mods públicos com licença; 85 têm movimentos. Cada um passa pelo Blender 4.0.2 de três jeitos, e o resultado é medido contra a curva antiga com a mudança calculada à parte. O Nifly, um leitor de outros, lê os 255 arquivos novos.

| Medida | Resultado |
| --- | --- |
| Sem mexer | 422 de 422 curvas iguais; 77 de 85 arquivos com os mesmos bytes. Nos outros 8 mudam só normais de algumas pontas, que o Blender recalcula |
| Todo objeto 10 para o lado | 81 de 81 curvas como pedido |
| Duas vezes mais lento | 420 de 420 curvas como pedido |
| Fora da medida | 2 curvas de movimentos com chaves a menos de 1/240 s: nenhum editor as mostra, e o motor avisa |
| Nifly | Acha as mesmas chaves nos 255 |
| Recusados | Nenhum. Em 6 movimentos, uma peça parada não tinha lista de chaves e não podia se mover. Desde `76f5544` ela pode: ganha uma lista própria no fim do arquivo |

- **O que o teste mostrou e foi corrigido:** o Blender grava uma peça animada na pose do quadro que está na tela, e o motor tomava isso por mudança na geometria (18 de 83 modelos voltavam diferentes, e dois eram recusados). Nomes repetidos se misturavam. Uma peça de tamanho zero perdia o giro. Longe do centro, o arredondamento parecia um deslocamento.
- **Quadros por segundo:** com os 24 do Blender, 33 de 80 curvas perdiam picos ou eram cobradas errado pelo teste. Com o número que o motor passou a dizer (`frames_each_second`), nenhuma.
- **Limites:** cores, luzes, visibilidade e partículas que mudam com o tempo são só citadas (mais de 2.500 nos 395 modelos). Nenhum jogo mostrou o resultado.

### Movimentos em arquivo próprio (`.kf`)
`reverseforge/kf.py`, para a versão 20.2.0.7 (Fallout 3 e New Vegas, e o que ferramentas exportam para o Skyrim). O pacote dá também o `skeleton.nif` mais próximo, e o editor mostra o personagem. As curvas suaves (*B-splines*), comuns nesses arquivos, são lidas como a fórmula manda, e viram listas de chaves só quando mudam.

Arquivos públicos com licença não há: de mais de 400 repositórios, só dois de teste do PyFFI, sem movimento; os outros não dizem licença ou derivam dos originais da Bethesda. Por isso a prova é contra o [PyFFI](https://github.com/niftools/pyffi) 2.2.3 (BSD), que **grava** os arquivos de teste com valores sorteados e **lê** o que o motor mudou: `scripts/pilot-kf.py`, `benchmarks/results/kf-1.json`, execução 53161544989.

| Medida | Resultado |
| --- | --- |
| Valores lidos pelo motor em 120 arquivos do PyFFI (852 ossos: 273 em curvas suaves, 290 em listas, 289 parados) | 57.816, nenhum fora: lugar a até 0,09 em 100, giro a até 0,05°, tamanho a até 0,0014 |
| Sem mudança, os mesmos bytes | 120 de 120 |
| Um osso mudado, lido pelo PyFFI | 2.880 lugares como pedidos, e os 2.880 giros do mesmo osso como eram |
| Os outros ossos | 732 de 732 iguais |

- **O que o teste mostrou e foi corrigido:** com poucos pontos e muito tempo, a curva suave saía com chaves de menos, e o erro chegava a 11 unidades em 100. Agora cada trecho ganha chaves até a reta caber nele.
- **Limites:** nenhum arquivo de um jogo foi aberto, e **nenhum jogo mostrou o resultado**. Oblivion (20.0.0.5) e Morrowind usam formas mais antigas, que não são lidas. Modelos do Fallout 3 (`.nif`) também não.

## 32. Animações de personagem do Skyrim (`.hkx`)
`scripts/pilot-hkx.py`, `benchmarks/results/hkx-1.json`, no mesmo trabalho do GitHub. 159 arquivos de três mods públicos com licença: 139 animações (65 simples, 74 em *splines*, 13.719 quadros) e 20 arquivos de comportamento, recusados com o motivo. O kit da Havok não é usado.

| Medida | Resultado |
| --- | --- |
| Animações simples contra o PyNifly | 65 de 65: cada quadro de cada osso, os nomes e os avisos |
| *Splines* contra o PyNifly | Lugar e tamanho iguais nas 74. O giro difere até 0,3°, pelo motivo abaixo |
| Sem mudança | 139 de 139 com os mesmos bytes |
| Com uma mudança conhecida | 139 de 139 como pedido, e o PyNifly lê o arquivo novo igual |
| serde-hkx, que lê todas as classes do arquivo | Aceita 128. Os outros 11 ele também recusa no original |
| Pelo Blender, sem mexer e com cada osso 10 para o lado | 24 de 24 e 24 de 24 |

- **A diferença nos giros:** eles vêm em 12 bits, e o PyNifly toma 2049 por zero; o motor, 2047. Lidos com 2049, os 74 ficam iguais aos dele. Quem decide são os arquivos: 2047 aparece 40.623 vezes, 2046 e 2048 cerca de 3.600 cada, e 2049, 3.148.
- **Volta em quadros simples,** a forma que um dos mods públicos usa. O arquivo fica maior.
- **Fallout 4** (Havok 2014.1, `benchmarks/results/hkx-2.json`): só **três** animações públicas com licença foram achadas, do mod FRIK (GPL-3.0), cada uma com um osso. As três são lidas quadro a quadro como o PyNifly lê, com a mesma diferença do zero nos giros. Sem mudança, voltam com os mesmos bytes; mudadas, voltam em *splines*, como pedido, e o PyNifly lê o mesmo. Muitos ossos e dois blocos só foram testados em arquivos nossos. O serde-hkx não conhece essa versão. As animações originais do jogo que estão nos testes do PyNifly não foram usadas.
- **Limites:** nenhum jogo mostrou o resultado.

## 33. REDengine 4: recursos, texturas, modelos e pacotes
`scripts/pilot-red.py`, trabalho `red` do GitHub, no Linux (`benchmarks/results/red-1.json`) e no Windows (`red-2.json`). São os oito pacotes `.archive` de mods públicos da seção 19, com 461 arquivos. O juiz é o [WolvenKit](https://github.com/WolvenKit/WolvenKit) 9.1.1 (GPL-3.0), rodado à parte; nada do código dele está no motor.

| Medida | Resultado |
| --- | --- |
| Pacotes desmontados e montados de novo | 8 de 8 **byte a byte** |
| Conteúdo igual ao que o WolvenKit tira | 461 de 461 |
| Recursos lidos campo a campo contra o JSON dele | 27.297 valores em 457 recursos, nenhum diferente |
| Sem mudança, direto e pelo nosso JSON | 457 de 457 voltam aos mesmos bytes, nos dois caminhos |
| Um pacote nosso com 19 arquivos mudados ou novos, lido pelo WolvenKit | 1.419 conferências, nenhuma errada. 13 são valores mudados pelo JSON, um de cada tipo de recurso |
| O modelo público com geometria, contra o GLB do WolvenKit | Pontos, normais, UV, cores, faces e partes iguais |
| O mesmo modelo movido, e com 84 vértices no lugar de 40 | O WolvenKit lê os pontos que pedimos |
| Dez texturas nossas, abertas pelo WolvenKit no Windows | Todos os pixels; a maior diferença é 1 em 255, do próprio BC |
| Três texturas feitas pelo WolvenKit, abertas por nós | Iguais, e regravadas nos mesmos bytes |

- **Defeito achado pelo WolvenKit e corrigido** (`a4d7ffd`): a primeira linha de uma textura da REDengine é a de baixo. As nossas PNG saíam de cabeça para baixo, e uma imagem editada teria entrado virada. O ícone “FM” de um mod público confirma. Agora a PNG vira na ida e na volta, e o DDS fica como está no jogo.
- **Uso das texturas:** os materiais dizem para que cada uma serve, e o fluxo por pedido (`graphics-plan`) usa isso. Imagens de menu ficam de fora, como nos outros jogos.
- **Limites:** nestes oito pacotes só um modelo traz geometria, e sem ossos; os com ossos estão abaixo. BC6H não é gravado. Os pacotes do jogo não foram abertos. **O Cyberpunk 2077 não carregou nada disto.**

**Modelos com ossos e pesos**, desde `6534722`. `scripts/pilot-redmesh.py`, no trabalho `redmove` do GitHub, no Linux (`benchmarks/results/redmesh-1.json`). As amostras são modelos que os autores fizeram e publicaram com licença MIT: a arma [boogu-dsx-smg](https://github.com/0xra0/boogu-dsx-smg) (`ed62e994`, 1 a 7 ossos), o inalador [cp2077-juice](https://github.com/spuddeh/cp2077-juice) (`edd2f6ae`) e os painéis de [let_there_be_flight](https://github.com/jackhumbert/let_there_be_flight) (`e7264b34`). As peças de carro deste último ficaram de fora, porque não está dito de onde vêm.

| Medida | Resultado |
| --- | --- |
| Modelos públicos lidos | 22 de 23. Um tem um bloco Oodle que o `ooz` não abre |
| Ida e volta pelo nosso GLB, com mais 30 modelos nossos | 52 de 52 nos mesmos bytes |
| Lidos pelo WolvenKit: como são, com pesos pintados e com vértices novos | 125 modelos, 599.490 vértices com ossos e 1.668 ossos. Pontos, UV, normais, pesos e lugar dos ossos iguais (maior diferença: 0,0000002) |
| Um dos públicos (`weaponset_muzzle`) | O WolvenKit no Linux também não abre o arquivo do autor, por causa de uma textura que vem dentro |
| Pelo Blender 4.0 sem mudar nada | 16 de 20 nos mesmos bytes; nos outros quatro, só 7 normais mudam |
| Um quinto dos vértices repintado no Blender | 20 modelos, 288.880 vértices como pedido (até 0,02) |
| A árvore dos ossos, tirada do `.rig`, na ida e na volta pelo Blender (`redmesh-2.json`, em `76024e6`) | 148 de 148 ossos ligados ao osso certo: 5 da arma pública, com o `.rig` do próprio autor, e 143 nossos |

- **Como o esqueleto é achado:** o modelo não diz qual é o seu `.rig`. O motor usa o que tem mais ossos dele, no mesmo pacote ou nos pacotes ao lado. Se dois servem igualmente e ligam os ossos de modos diferentes, nenhum é escolhido, e isso é dito. Só um `.rig` público foi achado; o de um corpo de personagem não foi testado.

- **Três defeitos achados com os arquivos públicos e corrigidos** (`ff396a1`): um osso chamado `neutral_bone`, nome que o exportador do Blender cria, era ignorado mesmo quando o modelo tem um de verdade; um vértice preso a nenhum osso não aceitava pintura; e um campo que o jogo deixa vazio fazia o motor recusar 11 modelos. Os dois primeiros valiam também para Skyrim, Unity e PhyreEngine.
- **Limites:** uma pintura que muda menos de 2% conta como nenhuma. De oito ossos por vértice, o GLB mostra os quatro mais fortes; isso só foi testado com arquivos nossos. Nenhuma amostra pública é um corpo de personagem. Os limites que o modelo guarda por osso (`boneVertexEpsilons`) não mudam. **O Cyberpunk 2077 não carregou nada disto.**

**Movimentos (`.anims`)**, desde `ce7b1ed`. `scripts/pilot-redmove.py`, trabalho `redmove` do GitHub, no Linux (`benchmarks/results/redmove-1.json`, em `8d9c48d`). As amostras públicas são os 47 arquivos que o [cyberpunk-codes](https://github.com/andreaolivato/cyberpunk-codes) (MIT, `aabd58d1`) fez para a fala dos personagens dele. Os movimentos dele que derivam de uma animação do jogo ficaram de fora.

| Medida | Resultado |
| --- | --- |
| Públicos: movimentos lidos e gravados nos mesmos bytes | 207 de 207, com 393.983 chaves de ossos e 2.961.859 de outros números |
| Públicos: ida e volta pelo nosso GLB | 47 de 47 arquivos nos mesmos bytes |
| Públicos: algumas linhas mudadas em cada movimento | 207 de 207; as outras 212.581 linhas não mudaram. Maior distância do pedido: 0,0052° e 0,00000006 no lugar |
| Nossos: 24 arquivos como são e os mesmos 24 mudados, lidos pelo WolvenKit | 48 de 48, 120 movimentos, 60.806 chaves. Lugar e tamanho: diferença zero; giro: 0,00002° |
| Nossos: abertos e gravados pelo Blender 4.0 sem mudar nada | 7 de 10 voltam aos mesmos bytes. Nos outros três ele arredonda o tempo: até 0,0006 no lugar, 0,0008 no tamanho e 0,007° |
| Nossos: ossos movidos 0,1 no Blender | 19 movimentos, 3.829 chaves entre 0,0994 e 0,1053 |

- **Defeito achado pelo WolvenKit e corrigido** (`1be9e99`): o motor lia as chaves simples antes dos giros compactados, e a ordem no arquivo é a inversa. O nosso arquivo de teste tinha o mesmo engano, e as 207 amostras públicas só têm giros compactados; por isso nada aparecia. Antes da correção, o WolvenKit abria 12 dos 48 arquivos.
- **Limites:** nenhuma amostra pública mistura os dois tipos de chave, então essa parte só tem prova com arquivos nossos. A forma `animAnimationBufferSimd` é informada e não é lida. O caminho que o personagem percorre fica à parte (`motionExtraction`), é informado e não é mudado. Um movimento que se soma a outro sai como está no arquivo, sem a pose de base. **O Cyberpunk 2077 não carregou nada disto.**

## 34. PhyreEngine: texturas, modelos, esqueletos e movimentos
`scripts/pilot-phyre.py`, trabalho `phyre` do GitHub, no Linux (`benchmarks/results/phyre-1.json`, em `678ca96`). Não há `.phyre` público com licença, então **todos os arquivos são nossos**: 20 pares de texturas e 72 modelos. O juiz é o [smbedit](https://github.com/AxBolduc/smbedit) (MIT, `4f201cf0`), escrito para outro jogo e compilado na máquina do teste. Ele mostra que dois programas sem parte em comum entendem o formato do mesmo jeito. Não mostra que um arquivo do Final Fantasy passa.

| Medida | Resultado |
| --- | --- |
| Conferências | 1.404, nenhuma diferença |
| Arquivos lidos por ele e gravados de novo nos mesmos bytes | 20 texturas e 72 modelos |
| Textura de outro tamanho, posta por nós e por ele | 20 de 20 com os mesmos bytes |
| Modelos: 24 como são, 24 com pontos, UV e pesos mudados, 24 com outra geometria e outras chaves | Nós, materiais, texturas, faces e pontos iguais nos 72 |
| Normais, UV e cores | Iguais em 48. Nos outros 24 os fluxos ficam lado a lado, e ele só lê o primeiro |
| Arquivos danificados de propósito | Cerca de 20.000 entre leitura e gravação, sem queda; o mais lento levou 0,07 s |

- **O que ele achou:** os nossos arquivos de teste guardavam um material sozinho, ao lado de listas de materiais, em uma forma que as duas descrições públicas leem de modos diferentes. Agora eles usam a forma que as duas leem igual, e o leitor aceita ambas.

**Ossos, pesos e movimentos** (`scripts/pilot-phyre-bones.py`, `benchmarks/results/phyre-bones-1.json`). O smbedit não os lê. O juiz é o [ed8pkg2glb](https://github.com/uyjulian/ed8pkg2glb) (MIT, `c076d638`), escrito sobre jogos reais, que o dono autorizou só para isto. São 192 arquivos nossos: os modelos acima e corpos com 24 ossos em árvore, 21 deles com vértices, cada um como é, mudado por um GLB e com outras chaves.

| Medida | Conferências |
| --- | --- |
| Diferenças | **0 de 115.794** |
| Ossos, na ordem do esqueleto, e as matrizes que os prendem | 3.216 |
| Vértices presos aos mesmos ossos com o mesmo peso | 9.920 |
| Curvas: de que osso, o que movem, se deslizam ou saltam | 3.864 |
| Chaves: momento e valor (maior diferença 3e-8) | 21.709 |
| Controle: uma mudança aparece na comparação | 64 de 64 |

- **Como rodou:** na VM, com `scripts/apart.py`. O programa é aceito pelo hash e só começa depois que onze barreiras são testadas por dentro: sem rede, sem outro processo, sem arquivos fora da pasta dele, sem variáveis. Landlock e seccomp do Linux, sem privilégios.
- **O que ele achou:** nada errado no leitor. Os nossos arquivos de teste eram mais simples que os de um jogo, e ele os recusou até terem o que os jogos guardam: o cabeçalho descrito como classes, campos ligados pelo número e a lista de ossos de cada parte como objetos. O nosso leitor já aceitava essas formas, e agora há teste para elas.
- **Não comparado:** a pose de repouso (`m_defaultPose`), que ele não lê.
- **Limites:** uma geometria nova não muda as caixas que o jogo usa para esconder o que está fora da tela, e o motor avisa. **Nenhum arquivo de um Final Fantasy foi aberto, e nenhum jogo mostrou o resultado** (TESTES_REAIS 6n).

## 35. O especialista em jogos públicos da Unreal, e a Unreal 4 de verdade
Três jogos abertos, feitos pela própria Unreal e publicados com licença: `mathworks-robotics/autonomous-excavator` (5.1), `SwiftMJ/FirstGame` (4.7, GPL-3.0) e `menchelab/vrnetzer_old` (4.2x, MIT). Os dois últimos são os primeiros pacotes da Unreal 4 medidos aqui. Trabalho `unreal` do GitHub, Linux e Windows; os números são do Linux.

**Do pedido ao passo “olhe no jogo”** (`scripts/pilot-specialist.py`, `specialist-1.json`, em `f430db2`):

| Jogo e pedido | Resultado | Quem conferiu |
| --- | --- | --- |
| 5.1, “change a 3D model of the excavator” | Achou 5 modelos, tirou, um foi mudado e voltou em um contêiner pequeno | retoc; o CUE4Parse lê o que foi pedido (diferença de 4,5e-8) |
| 5.1, “edit the scaffolding texture” | 15 candidatas; escolhida uma, trocada | retoc |
| 4.7, “edit the texture of the background” | 9 candidatas; escolhida uma, trocada | Só nós |
| 4.2x, “edit the texture of the controller” | 30 candidatas; escolhida uma, trocada | Só nós |
| 4.2x, “change the 3D model of the controller” | Um modelo mudado, em um PAK pequeno | O CUE4Parse lê o que foi pedido (3,8e-6) |
| 5.1, “textures of the ground 2x” | Recusado em `f430db2`; possível desde `919622b` | |
| 5.1, “change an animation” | Recusado: movimentos da Unreal não voltam | |

- **Todos param em “olhe no jogo”.** Só uma pessoa diz isso, e nenhum destes jogos foi aberto.
- **Sem o `ooz`**, no jogo em Oodle o caso para e diz a causa; com ele instalado, o mesmo caso continua.
- **Só pelos nomes** (sem abrir o conteúdo): “modelo” acertou 126 de 126 e “textura” 177 de 181. Mas 66 modelos e 61 texturas têm nomes que não dizem o que são. Por isso o motor lê a classe sempre que pode.

**Texturas da Unreal 4** (`unreal-textures-2.json`): a documentação dizia que havia suporte, com provas só da 5.x. Nos dois jogos, **0 de 627 abriam**. A Unreal 4 grava cada nível de outro modo (também com os pontos no fim do arquivo único, na 4.7). Agora abrem 623. Em todos os pacotes públicos:

| Pergunta | Resultado |
| --- | --- |
| Texturas achadas | 837, com a mesma em mais de um pacote |
| Lidas, e abertas pelo Pillow | 711 |
| Tirar e pôr de volta dá os mesmos bytes | 711 de 711 |
| Recusadas, com o motivo | 126: cubos, listas e volumes, formatos não tratados, e 16 com níveis em uma ordem desconhecida |
| Trocadas em um pacote pequeno, lidas pelo repak | 10 de 10 |

**Texturas de outro tamanho na Unreal 4** (`scripts/pilot-unreal-grow.py`, `unreal-grow-1.json`, em `96da2bb`). Cada textura ganha um nível novo, com o dobro do lado e bytes que nenhuma outra tem. O CUE4Parse lê o jogo como é, e depois só o pacote novo; cada nível precisa ter o tamanho e o SHA-256 pedidos.

| Pergunta | 4.7 | 4.2x |
| --- | --- | --- |
| Texturas do jogo que ele e nós lemos igual, nível por nível | 412 de 412 | 211 de 211 |
| Crescidas e lidas como pedido | 411 de 411 | 134 de 134 (77 não entraram, para o pacote não passar de 700 MB) |
| Diminuídas de novo: os bytes do jogo | 410; 1 recusada, com o motivo | 134 |

- **O que isto não mostra:** que o jogo carrega ou exibe o nível novo. Um limite de tamanho do próprio jogo pode escondê-lo.

**E na Unreal 5.3 e mais novas, em contêiner** (`uetex._loaded`). O cabeçalho tem uma lista com o lugar e o tamanho de cada nível; o motor a refaz, com tudo o que vem depois dela. Em 320 texturas de cinco contêineres públicos (um mod do Oblivion Remastered e projetos da 5.8 e da 6.0): o mesmo tamanho devolve os mesmos bytes em 320, e 2 e 4 vezes maior e de volta, em 640 de 640. No mesmo piloto, o CUE4Parse lê como pedido as 9 texturas da 5.8 e as 9 da 6.0. O retoc confere os contêineres da 5.3 e da 5.8; a versão 0.1.5 dele não conhece a 6.0. O mod da 5.3 vem sem as listas do jogo: com as de outro projeto, o CUE4Parse só lê 44 das 284 texturas originais, e lê 44 das crescidas. As outras 240 ficam sem segunda testemunha para os pontos. 

**E na 5.0 e na 5.1** (`uetex._first`, `919622b`, `unreal-grow-2.json`, execução 53120666294 em `a01fa9e`). Aqui não há lista no cabeçalho: cada nível tem um registro, e o lugar dos pontos é contado como no cabeçalho de antes do empacotamento. Isso saiu de 384 texturas de dois jogos públicos, sem uma exceção (`scripts/study-unreal-levels.py`).

| Pergunta | 5.0, `Chuchocoronel/Origami-Siege` (MIT) | 5.1, escavadeira |
| --- | --- | --- |
| Texturas do jogo que o CUE4Parse e nós lemos igual | 163 de 163 | 238 de 238 |
| Crescidas e lidas como pedido | 101 de 101 | 108 de 108 |
| Diminuídas de novo: os bytes do jogo | 101 | 108 |
| Não entraram, para o pacote não passar de 700 MB | 61 | 129 |
| Contêiner novo no retoc | conferido | conferido |

A medição inclui quatro formatos sem blocos: `G8` (também como PNG e no pedido em palavras), `G16`, `R16F` e `FloatRGBA` (só como DDS). Nas amostras da 5.8 e da 6.0 e em dois jogos da Unreal 4, as 18 texturas desses formatos voltam com os mesmos bytes. O CUE4Parse lê como pedido os da 5.8 e da 6.0, também crescidos.

A 5.2 usa a mesma forma, pelo que se sabe, mas nenhum jogo dela foi medido. Se os registros forem outros, a textura é recusada.

## 36. Modelos da Unreal com ossos, e uma lista de propriedades emprestada de outro jogo
`Chuchocoronel/Origami-Siege` (5.0, MIT) tem inimigos com ossos e movimentos, mas não publica o programa do jogo. Sem ele não há lista de propriedades, e os recursos não abrem. Estudo no GitHub, Linux, execução 53120150295 em `a3baab7` (`scripts/study-unreal-names.py`, `pilot-unreal-back.py --siege`, `unreal-bones-1.json`).

**A lista da escavadeira (5.1) serve, se sair dela o que veio depois da 5.0:**

| O que o CUE4Parse lê | Com a lista da 5.1 | Com a lista ajustada |
| --- | --- | --- |
| Modelos sem ossos, com os triângulos e o tamanho que a Unreal gravou | 79 de 79 | 79 de 79 |
| Modelos com ossos, com os triângulos que a Unreal gravou | 0 de 4 | 4 de 4 (24, 44, 7 e 1 ossos) |
| Movimentos | 0 de 6 | 6 de 6 (19 a 39 quadros, 0,75 a 1,58 s) |

- **O que foi medido e o que foi suposto.** As posições provam que sobra uma propriedade em `SkeletalMesh` e uma em `AnimSequenceBase`. Não provam qual: tirar outra das vizinhas (20 na primeira, 3 na segunda) também lê tudo nestes arquivos. Escolhemos `MinQualityLevelLOD` e `bLoop`, que até onde sabemos só entraram na 5.1. Um jogo que preencha as vizinhas pode desmentir isso.
- **No motor** (`uenames.py`, `unreal_models._borrowed`): um jogo sem programa usa a lista de outro jogo já visto neste computador, da mesma versão ou de uma versão cuja diferença foi medida. Hoje só há uma: da 5.1 para a 5.0. O recibo diz de onde veio a lista, e o modelo só sai se os triângulos forem os que a Unreal gravou.

**Mudados e postos de volta em um contêiner pequeno:**

| Pergunta | Com ossos | Sem ossos |
| --- | --- | --- |
| Modelos, e quantos são Nanite (recusados) | 4, 1 | 79, 2 |
| Sem mudança, os mesmos bytes | 3 de 3 | 77 de 77 |
| Todos os pontos mudados, e lidos como pedido pelo CUE4Parse | 3 de 3 | 77 de 77 |
| O mesmo, com o jogo na frente | 3 de 3 | 77 de 77 |

- O retoc conferiu o contêiner dos 77 em outra execução (53117346367); o dos três com ossos ainda não.
- **Erro achado e corrigido: o Blender encolhia os modelos com ossos.** Só de passar pelo Blender, sem mudança nenhuma, os pontos voltavam até 62%, 80% e 51% do tamanho do modelo fora do lugar (execução 53122116770), e o motor aceitava isso como uma mudança da pessoa. A causa: o osso raiz desses modelos tem tamanho 100, e o Blender ignora o tamanho de um osso em repouso. Agora o `.glb` sai com os ossos sem tamanho próprio, no mesmo lugar e giro (`uemesh._unsized`). Medido de novo (53124349813): 3 de 3 com ossos e 40 de 40 sem ossos voltam iguais.
- **Falta:** um motor da Unreal abrir qualquer resultado. Os pesos foram comparados depois: seção 37.

## 37. Movimentos e pesos dos ossos da Unreal
O mesmo jogo público da seção 36 (`Chuchocoronel/Origami-Siege`, 5.0, MIT), no GitHub, Linux, execução 53127182772 em `c56c145` (`scripts/pilot-unreal-moves.py`, `pilot-unreal-back.py --siege`; `unreal-moves-1.json`, `unreal-bones-2.json`). As chaves e os pesos são lidos no próprio recurso por código nosso, e o CUE4Parse é a segunda testemunha.

**Movimentos** (seis, de 1 a 44 ossos e de 19 a 39 quadros):

| Pergunta | Resultado |
| --- | --- |
| Chaves de lugar, giro e tamanho iguais às do CUE4Parse | 3.431 de 3.431; maior diferença 0,00002 cm |
| Sem mudança, os mesmos bytes | 6 de 6, também depois de passar pelo Blender 4.0.2 |
| Mudados e lidos como pedido pelo CUE4Parse, sozinhos e com o jogo na frente | 6 de 6 |
| No Blender, cada osso movido 10 cm | 6 de 6: 10 cm com erro de até 0,0004 cm, e giros mantidos |
| Movimento mais longo | Recusado, com o motivo, 6 de 6 |

**Pesos** (três modelos; o quarto é Nanite):

| Pergunta | Resultado |
| --- | --- |
| Vértices com os pesos que o CUE4Parse lê | 21.318 de 21.318 |
| Pesos pintados, e lidos de volta | 1.786 vértices; maior diferença 0,5%, o arredondamento em 8 bits |
| Ida e volta pelo Blender sem mudança | 3 de 3 iguais |

- **Erro achado e corrigido:** na primeira medida (53125618643), 113 vértices diferiam e voltavam do Blender "mudados" sem ninguém tocar neles. Eles têm mais de quatro ossos, e o `.glb` só leva os quatro mais fortes. Agora isso não conta como mudança, e o recurso guarda todos. Se a pessoa muda um desses vértices, ele fica com os quatro do `.glb`, no máximo.
- **O modelo e o movimento saem com o mesmo esqueleto**, com os mesmos nomes de osso, para juntar os dois no Blender.
- **Limites:** só os ossos que o movimento já move, no mesmo tempo. Um vértice só vai para ossos que a parte dele já usa; tecido é recusado; os outros níveis de detalhe ficam com os pesos antigos. Na 6.0 só houve leitura e regravação de arquivos de teste do CUE4Parse, e ele próprio não abre aqueles movimentos. ACL: abaixo.
- **Falta:** um motor da Unreal mostrar qualquer resultado.

**Compactação ACL.** Muitos jogos novos guardam os movimentos com a [Animation Compression Library](https://github.com/nfrechette/acl) (MIT). O leitor e gravador `acl.py` é nosso, sem programa de outros. O juiz é a própria ACL, compilada na máquina do teste (`-f only=acl`, execução 53163811730, `acl-1.json`): 300 movimentos feitos por ela, com trechos, nomes, repetição e quadros deixados de fora.

| Pergunta | ACL 2.0.6 | ACL 2.1.0 |
| --- | --- | --- |
| Valores lidos iguais aos dela | 2.611.440; maior diferença 0,0000004 | 2.604.890; maior diferença 0,0000003 |
| Regravados sem mudança nos mesmos bytes | 150 de 150 | 150 de 150 |
| Mudados, e a ACL os abre como pedido | 150 de 150 | 150 de 150 |
| As linhas que ninguém mudou | Bit a bit iguais | Bit a bit iguais, menos em 3 movimentos cujos quadros deixados de fora voltaram |

**Quatro jogos públicos** (MIT, baixados dos Releases deles, só lidos; `-f only=unreal-acl`, execução 53167561061 em `5719ad2`, `unreal-acl-1.json`):

| Jogo | Unreal | Movimentos | Compactação | Mudados e relidos | Chaves iguais às do CUE4Parse | Pelo Blender |
| --- | --- | --- | --- | --- | --- | --- |
| `FahimKamal/UE5_CastleBlockout` | 5.5 | 793 | **ACL 2.1 em 782** | 782 de 782, abertos pela ACL | 151.472 em 14 movimentos; 0,0002 cm | 14 de 14 |
| `FahimKamal/UE5_MazeEscape` | 5.5 | 10 | Da engine | 10 de 10 | 28.997; 0,000003 cm | 10 de 10 |
| `knapeczadam/dae-game-engine-fundamentals` | 5.4 | 10 | Da engine | 10 de 10 | 28.595; 0,000003 cm | 10 de 10 |
| `miguelrg14/UE_Lab` (Pawn Change) | 5.8 | 10 | Da engine | 10 de 10, relidos só por nós | **Sem juiz:** ele devolve esses movimentos vazios | Não feito: o esqueleto vem dele |

- **No jogo grande**, a ACL leu 31.476.736 valores dos blocos reais, e o nosso leitor deu os mesmos (maior diferença 0,0000013). Das linhas que ninguém pediu para mudar, 197.646 ficaram bit a bit iguais. Cada movimento muda em cerca de 0,1 s.
- **Dois defeitos achados por jogos reais e corrigidos.** Um movimento com avisos de passo ao lado (outros objetos no mesmo arquivo) não podia crescer: 53 de 81 eram recusados, agora nenhum (`c035c82`). Na 5.8 o arquivo termina no último objeto, sem a marca de 4 bytes: 8 de 10 eram recusados, agora nenhum, e vale também para texturas (`d35ea7b`).
- **Espaço curto:** quando a volta do editor não cabe no formato inteiro, os giros vão em 16 bits. A maior diferença medida em um giro que ninguém mudou foi 0,0002 (cerca de 0,02 grau), nos movimentos compactados pela engine.
- **Recusado, com o motivo:** ACL com banco de dados à parte, versões 2.2 em diante, e qualquer bloco que não volte aos mesmos bytes.
- **Outros jogos prontos e com licença, para a próxima amostra** (não repetir a busca; 1.269 repositórios vistos): `hutler/SpallUE5` (5.8), `raulcastar/MARE-Lunar-Simulator` (5.7), `miguelrg14/UE_Lab` (outros projetos, 5.8), `knapeczadam/dae-game-design-1`, `dark-dylan-dev/UE_Networking_PvP`, `lucoiso/UEProject_Elementus`, `hon454/unreal-horde-optimization-lab`, `Zilfaan/TopDownZoneGame`. `lootera89/MiSideDietDiary` fica fora: parece trazer arquivos de um jogo vendido.
- **Nenhum motor da Unreal abriu o resultado.**

## 38. Texturas maiores com IA: fidelidade e aparência em separado
`scripts/bench-texture-ai.py`; `benchmarks/results/texture-ai-1.json`; o que o motor usa vem em `reverseforge/texture_results.json`. Execuções 53184776870, 53203751151, 53206070559 e 53206073780 no GitHub (`-f only=texture-ai` e `texture-ai-families`), no processador. Seis partes da primeira caíram por recusa do site das texturas e foram feitas na VM, que repetiu 75 de 76 linhas iguais. O tempo da VM não entra.

**Como foi medido.** 27 materiais CC0 do ambientCG e do Poly Haven, publicados depois de 19/05/2025, a data do modelo mais novo treinado nesses dois sites. O UltraSharpV2 foi treinado com imagens do próprio autor, que não são públicas. O original tem 512 de lado. Ele é reduzido, gravado como o jogo gravaria, ampliado por cada método e comparado com o original. O Lanczos e o bicúbico são **só o controle**: recebem os mesmos arquivos e mostram quanto um modelo acrescenta. Não são opção de remaster.
- **Fidelidade** (erro, SSIM): os mesmos valores nos mesmos lugares.
- **Aparência** (diferença de aparência, LPIPS, DISTS; menor é melhor): o mesmo tipo de superfície, mesmo com os grãos em outro lugar.

**Cores, 2x, a partir de BC1** (o caso comum em jogos de computador):

| Método | Diferença de aparência | LPIPS | DISTS | Detalhe fino | Erro | SSIM | Mais perto que o Lanczos em | Com defeito que o original não tem |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| HDcube 3 | 0,097 | 0,17 | 0,18 | 86% | 4,8 | 0,77 | 26 de 27 | borrão 3, emenda 1 |
| PBRify Upscaler V4 | 0,104 | 0,17 | 0,17 | 98% | 4,5 | 0,81 | 24 de 27 | borrão 2, halo 2, detalhe inventado 2, emenda 2 |
| PBRify RPLKSRd V3 | 0,105 | 0,18 | 0,18 | 77% | 4,5 | 0,81 | 22 de 27 | borrão 6, emenda 3, halo 1 |
| HDcube | 0,114 | 0,20 | 0,20 | 75% | 5,0 | 0,77 | 19 de 27 | borrão 7, emenda 1 |
| PBRify SPAN V4 | 0,120 | 0,18 | 0,18 | 66% | 4,3 | 0,81 | 16 de 27 | borrão 10 |
| LSDIRplusC | 0,121 | 0,19 | 0,20 | 97% | 5,3 | 0,76 | 18 de 27 | borrão 1, cores 1, halo 1 |
| NomosUniDAT2 box | 0,121 | 0,20 | 0,22 | 74% | 4,6 | 0,81 | 22 de 27 | nenhum |
| UltraSharpV2 | 0,122 | 0,20 | 0,19 | 58% | 4,0 | 0,85 | 16 de 27 | borrão 9, emenda 1 |
| HDcube Compact | 0,123 | 0,20 | 0,18 | 58% | 4,2 | 0,83 | 22 de 27 | borrão 11 |
| HDcube 4 Compact | 0,127 | 0,19 | 0,18 | 68% | 4,3 | 0,82 | 15 de 27 | borrão 15 |
| PBRify SPAN Neutral | 0,129 | 0,19 | 0,19 | 61% | 4,2 | 0,81 | 14 de 27 | borrão 17 |
| UltraSharpV2 Lite | 0,132 | 0,22 | 0,20 | 67% | 4,4 | 0,82 | 15 de 27 | borrão 5, halo 1 |
| **Lanczos** (controle, sem IA) | 0,133 | 0,37 | 0,23 | 52% | 4,0 | 0,85 | – | nenhum |
| NomosUniDAT2 multijpg | 0,133 | 0,20 | 0,19 | 62% | 4,4 | 0,82 | 14 de 27 | borrão 12, cores 1, emenda 1 |
| Bicúbico (controle, sem IA) | 0,141 | 0,33 | 0,23 | 46% | 4,0 | 0,85 | 2 de 27 | nenhum |
| RealisticRescaler | 0,143 | 0,23 | 0,24 | 76% | 4,9 | 0,76 | 10 de 27 | borrão 16, emenda 3, cores 2, halo 1, detalhe inventado 1 |
| RealESRGAN_x2plus | 0,159 | 0,28 | 0,23 | 68% | 5,0 | 0,77 | 10 de 27 | borrão 13, emenda 3, cores 2, halo 1, detalhe inventado 1 |
| RealESRGAN_x4plus | 0,165 | 0,26 | 0,23 | 61% | 4,8 | 0,80 | 8 de 27 | borrão 13, cores 1, emenda 1 |

- **O PBRify V4 é o mais equilibrado:** segundo em aparência no 2x, primeiro no 4x em BC1, primeiro no LPIPS, e com licença livre (CC0). O HDcube 3 vence no 2x pela nossa medida, mas o autor não diz com que treinou.
- **O UltraSharpV2, o preferido do dono a olho, é o modelo mais fiel aos valores** (erro e SSIM quase iguais aos do controle em 2x), e por isso fica no meio da lista em aparência: muda pouco, acrescenta pouco. A medida não confirma o primeiro lugar que os olhos deram a ele, e também não o desmente: nenhuma textura daqui é do FFXII. O perfil `remaster` mantém a ordem do dono.
- **O UltraSharpV2 Lite é o melhor em 4x sem compressão**, com folga e em cerca de um nono do tempo do V2. Em BC1 ele cai para o meio: os blocos do BC1 o atrapalham.
- **As duas notas discordam, e por isso nunca viram uma.** Ordenar por erro daria a vitória a quem não acrescenta nada.
- A nossa medida de aparência ordena os métodos parecido com o LPIPS (0,69) e o DISTS (0,63), feitos com a opinião de pessoas. O erro não tem relação com eles (-0,11 e -0,06).
- **O Real-ESRGAN x4plus, o padrão da instalação, é o último em 2x:** mais perto que o controle em 8 de 27. O padrão não mudou: trocar depende da placa e dos olhos do dono. Os planos já recomendam outro modelo e dizem qual falta.

**Diferença de aparência em 4x, e o tempo:**

| Método | 4x, BC1 | 4x, sem compressão | 4x, 256 cores | Segundos por megapixel, 4x | 2x |
| --- | --- | --- | --- | --- | --- |
| PBRify Upscaler V4 | 0,138 | 0,119 | 0,122 | 65 | 561 |
| HDcube 3 | 0,147 | 0,140 | 0,141 | 25 | 194 |
| NomosUniDAT2 box | 0,147 | 0,091 | 0,093 | 76 | 671 |
| PBRify SPAN V4 | 0,150 | 0,145 | 0,148 | 0,97 | 5,47 |
| PBRify RPLKSRd V3 | 0,151 | 0,130 | 0,132 | 11 | 91 |
| LSDIRplusC | 0,154 | 0,095 | 0,095 | 26 | 206 |
| HDcube 4 Compact | 0,155 | 0,142 | 0,144 | 1,11 | 6,36 |
| NomosUniDAT2 multijpg | 0,157 | 0,169 | 0,171 | 82 | 707 |
| UltraSharpV2 Lite | 0,157 | 0,078 | 0,081 | 9,00 | 72 |
| HDcube | 0,160 | 0,150 | 0,150 | 21 | 164 |
| PBRify SPAN Neutral | 0,165 | 0,166 | 0,169 | 0,90 | 4,94 |
| UltraSharpV2 | 0,171 | 0,112 | 0,122 | 84 | 722 |
| RealisticRescaler | 0,173 | 0,169 | 0,170 | 19 | 156 |
| RealESRGAN_x4plus | 0,201 | 0,198 | 0,200 | 24 | 188 |
| **Lanczos** (controle, sem IA) | 0,203 | 0,168 | 0,171 | 0,07 | 0,08 |
| Bicúbico (controle, sem IA) | 0,215 | 0,181 | 0,184 | 0,02 | 0,02 |

- O PBRify SPAN V4 (8 MB) entrega boa parte do ganho de 4x em cerca de 1% do tempo do PBRify V4. É a escolha para lotes grandes sem placa de vídeo.

**Por material** (os três modelos mais próximos; por último, o controle nos três casos):

| Material | Texturas | 2x, BC1 | 4x, BC1 | 4x, sem compressão | Lanczos |
| --- | --- | --- | --- | --- | --- |
| Alvenaria | 10 | HDcube 3 0,078; HDcube 0,085; PBRify Upscaler V4 0,086 | HDcube 3 0,111; HDcube 0,118; NomosUniDAT2 box 0,120 | UltraSharpV2 Lite 0,069; NomosUniDAT2 box 0,089; LSDIRplusC 0,090 | 0,109 / 0,183 / 0,165 |
| Chão | 7 | PBRify RPLKSRd V3 0,087; HDcube 3 0,105; HDcube 4 Compact 0,112 | HDcube 4 Compact 0,125; PBRify SPAN V4 0,131; PBRify SPAN Neutral 0,136 | UltraSharpV2 Lite 0,069; NomosUniDAT2 box 0,088; LSDIRplusC 0,088 | 0,140 / 0,183 / 0,137 |
| Madeira | 6 | PBRify RPLKSRd V3 0,088; PBRify Upscaler V4 0,091; HDcube 3 0,098 | PBRify Upscaler V4 0,138; PBRify RPLKSRd V3 0,141; NomosUniDAT2 box 0,150 | UltraSharpV2 0,085; UltraSharpV2 Lite 0,087; NomosUniDAT2 box 0,091 | 0,133 / 0,217 / 0,175 |
| Tecido | 4 | HDcube 3 0,130; LSDIRplusC 0,132; PBRify Upscaler V4 0,139 | PBRify Upscaler V4 0,147; UltraSharpV2 Lite 0,176; NomosUniDAT2 multijpg 0,186 | NomosUniDAT2 box 0,103; UltraSharpV2 Lite 0,104; LSDIRplusC 0,121 | 0,178 / 0,270 / 0,222 |

- A ordem muda com o material e com a compactação. Por isso `auto` escolhe textura por textura quando o nome diz o material. Com quatro a dez texturas de cada, diferenças pequenas não decidem nada.

**Mapas normais** (erro das direções / diferença de aparência):

| Método | 2x, BC7 | 4x, sem compressão | 4x, BC5 | 4x, BC7 | 4x, BC1 |
| --- | --- | --- | --- | --- | --- |
| Normal RG0 | 4,8° / 0,06 | 6,2° / 0,09 | 6,5° / 0,11 | 6,7° / 0,10 | 8,2° / 0,16 |
| Normal RG0 BC7 | 5,1° / 0,07 | 6,6° / 0,11 | 6,7° / 0,14 | 6,9° / 0,12 | 9,6° / 0,18 |
| Normal RG0 BC1 | 5,8° / 0,10 | 7,1° / 0,15 | 6,8° / 0,15 | 7,1° / 0,14 | 9,2° / 0,17 |
| Regras (sem IA) | 3,6° / 0,13 | 4,6° / 0,23 | 4,9° / 0,28 | 4,7° / 0,25 | 6,3° / 0,28 |

- Os modelos devolvem relevo fino, e as direções ficam menos exatas em todos os casos. Por isso `faithful` e `remaster` ficam com as regras, e `detailed` propõe o RG0 com esse aviso. O LPIPS e o DISTS não servem para mapas normais, e nada aqui confirma a nossa medida neles.

**O que não deu certo ou mudou uma decisão**
- **Contar todo defeito apontado.** O próprio original, olhado do mesmo jeito, recebe os avisos: halo em 70 a 88% das texturas, emenda em 21 a 48%, detalhe inventado em 24 a 55%. Agora só conta o que o original não mostra.
- **Deixar as cores do modelo** (`tones=model`): não aproxima a aparência e muda as cores em até 22 de 27 texturas (HDcube). Continua sendo opção, nunca recomendação.
- **Escolher para `creative` só pelo detalhe:** o Nomos Uni DAT2 multijpg dava 207% do detalhe de uma superfície real em 4x, porque ruído também é detalhe. Agora só entra quem fica mais perto de uma superfície real que o controle.
- **Folhas com vários materiais:** o erro junto das divisas é parecido com o de dentro em todos os métodos (só duas folhas).
- **Gravar o resultado em BC7** quase não muda a ordem dos métodos.
- **Texturas que o modelo pode ter visto no treino** (6 materiais antigos): nenhum ganho visível sobre as novas. Seis são poucas para excluir o efeito.

**Limites.** Dez materiais são de alvenaria, sete de chão, seis de madeira e quatro de tecido. Metal, personagens, folhagem e interface não foram medidos, e o conselho para eles sai como hipótese. Nenhuma textura é de um jogo. Nenhuma pessoa julgou estes resultados: LPIPS e DISTS são substitutos. Os tempos são de um processador; os da RTX 5070 dependem do dono (TESTES_REAIS 6p).

## 39. Mapas de material: o verde dos mapas normais, e mapas feitos só da cor
`scripts/bench-texture-ai.py green` e `maps`; `benchmarks/results/texture-green-1.json` e `texture-maps-1.json` (execução 53184776870). Materiais CC0 do ambientCG e do Poly Haven.

**Para que lado vai o verde.** DirectX e OpenGL guardam o verde de um mapa normal ao contrário, e um engano troca luz por sombra. `normal-convention` lê isso nos próprios pixels: uma superfície só tem uma altura em cada ponto, e com o verde virado as inclinações deixam de fechar. 200 mapas, todos publicados como OpenGL:

| Tamanho | Com resposta | Contra o que o autor diz |
| --- | --- | --- |
| Como publicado | 191 de 200 | 2 |
| 512 | 188 | 3 |
| 512 em BC5 | 183 | 3 |
| 128 | 176 | 4 |

- Os mesmos dois (`medieval_blocks_02` e `red_sandstone_pavement`, do Poly Haven) aparecem em todos os tamanhos. Pode ser que o mapa publicado esteja mesmo virado; isso não foi confirmado.
- Por isso um mapa sozinho não decide por um jogo: são precisos cinco, e quatro em cada cinco de acordo.

**Mapas feitos só da cor: resultado negativo.** 30 materiais publicados depois do treino dos modelos, a 512, contra o mapa verdadeiro do autor:

| Mapa | Modelo | Sem modelo | O modelo ficou mais perto em |
| --- | --- | --- | --- |
| Normal, erro em graus | PBRify Normal V3: 9,7 | Mapa liso: **7,2** | 3 de 30 |
| Rugosidade, erro de 0 a 255 | PBRify Roughness V2: 70,1 | Um valor médio só: **55,0** | 5 de 30 |
| Altura, semelhança de −1 a 1 | PBRify Height: 0,08 | O brilho da cor: 0,02 | Os dois quase não acertam |

- A rugosidade saiu até invertida em 15 dos 30. Conferi se o modelo grava brilho no lugar de rugosidade: virar o resultado também não ajuda (melhora 4 de 12).
- **Decisão:** `texture-map` continua como comando e avisa que é um palpite. Nenhum plano, tarefa ou pacote põe um mapa desses em um jogo sozinho. Um mapa liso ou o mapa original ampliado é a escolha segura.
- **Limite:** erro em graus castiga um relevo plausível no lugar errado. Ele não diz que a superfície fica feia, só que não é a verdadeira.

## 40. Reconhecer o material de uma textura só de olhar
`scripts/bench-material-eyes.py`; `benchmarks/results/material-eyes-1.json`. 164 texturas CC0 do ambientCG e do Poly Haven, cada uma com o material que o autor deu: 96 de alvenaria, 25 de madeira, 23 de chão, 11 de tecido e 9 de metal. Responder sempre “alvenaria” já acerta 59%. No processador da VM.

| Modelo | Como decide | Acerto, como publicada | Acerto, a 128 em BC1 | Segundos por imagem |
| --- | --- | --- | --- | --- |
| SigLIP 2 base (Apache-2.0) | Palavras | 80% | 69% | 0,37 |
| SigLIP 2 base | Vizinhas parecidas | 71% | 61% | 0,37 |
| CLIP ViT-B/32 da LAION | Palavras | 73% | 63% | 0,08 |
| CLIP ViT-B/32 da LAION | Vizinhas parecidas | 66% | 65% | 0,08 |
| DINOv2 small | Vizinhas parecidas | 68% | 63% | 0,11 |

- Por material, o SigLIP 2 acerta 92% da madeira e só 56% do metal, como publicadas. Nas pequenas em BC1, a diferença para responder sempre “alvenaria” é de dez pontos. Sozinho, isso não serve para separar um jogo.
- **Decisão:** ele só fala quando a resposta vence a segunda com folga (0,025) e só diz pedra ou madeira. Com essa regra, no aspecto de jogo antigo, acertou 92% das 26 respostas no ambientCG e 96% das 24 no Poly Haven. O resto fica sem resposta, e ele é a voz mais fraca: nome, pasta e pacote de conhecimento vêm antes.
- **Limites:** o corte foi escolhido olhando estas mesmas texturas, então os 92% e 96% são otimistas; falta conferir em outras. São 50 respostas ao todo. Nenhuma textura é de um jogo. Personagens, folhagem e água não foram medidos.

## 41. O que uma textura mostra, pelos modelos que a usam
`scripts/bench-texture-users.py`; `benchmarks/results/texture-users-1.json`. Oito mods públicos de Skyrim e Fallout 4 com licença, 443 modelos, 565 texturas citadas. A pasta do modelo diz o que ele é; a pasta da textura, que o jogo padroniza, é a resposta de conferência.

| Modelos que usam a textura | Respostas | Conferíveis pela pasta | Iguais |
| --- | --- | --- | --- |
| Um só | 51 | 38 | 22 |
| Dois ou mais, com quatro em cinco de acordo | 35 | 32 | 30 |

- **Um modelo sozinho não é resposta:** um efeito de magia usa uma pedra, uma flecha ou uma planta que já existia. Por isso o motor pede dois.
- Os dois erros que sobram são a cor e o normal de um machado que fica na pasta de objetos. Chamar de arma também faz sentido.
- **Ajuda pouco nestes mods:** só 3 respostas eram novas, porque as pastas das texturas já dizem quase tudo. O ganho esperado é em jogos com pastas que não dizem nada, e isso **não foi medido**.
- **Limites:** o mínimo de dois foi escolhido nestes mesmos mods. No FFXII os mapas e os modelos deles ficam na mesma pasta, então nada muda ali.

## 42. A mesma imagem em outro tamanho ou compactação
`scripts/bench-texture-same.py`; `benchmarks/results/texture-same-1.json`. 199 texturas CC0, com cópias menores feitas por nós. Cada imagem vira 16 por 16 tons e uma cor média; a cópia precisa ter tons parecidos (0,95), cor próxima e a mesma proporção.

| Cópia | Achadas, de 157 | Ligadas à imagem errada |
| --- | --- | --- |
| Metade ou um quarto do tamanho | 157 | 0 |
| Metade, em BC1 | 153 | 0 |
| Um quarto, em BC1 | 148 | 0 |
| Um oitavo, em BC1 | 118 | 0 |

- **42 das 199 ficam sem resposta**: são lisas demais, e duas paredes lisas não são a mesma imagem. Nenhuma textura diferente foi ligada a outra.
- Comparar 30 mil imagens leva 6 segundos na VM.
- Serve de dica para objeto e material. Nada é apagado nem deixado de fora por ser cópia. Os mesmos bytes já eram achados pelo hash, e só são ampliados uma vez.
- **Limite:** cópias recortadas, giradas ou com outra cor não são achadas. Nenhuma textura é de um jogo.

## 43. Mapas de valores com um modelo feito para cores
Roughness, AO, height e metalness não têm um modelo próprio. Com `--maps ai`, o motor deixa um modelo de cor trabalhar e prende o resultado aos valores do mapa. Nove mapas CC0 do Poly Haven, de seis materiais, reduzidos a 64 pixels e ampliados 4x no processador. As diferenças são de 255.

| Modelo | Maior diferença, já preso | Mais perto do mapa verdadeiro que o cálculo |
| --- | --- | --- |
| PBRify SPAN V4 | 0,83 | 5 de 9 |
| PBRify Upscaler V4 | 0,91 | 6 de 9 |
| RealisticRescaler | 1,25 | 4 de 9 |
| UltraSharp V2 | 1,31 | 5 de 9 |

- A diferença é a média depois de reduzir o resultado ao tamanho do original. Sem prender, os modelos chegaram a 12,5. O motor recusa acima de 2. Nenhum valor saiu da faixa do mapa.
- **Ganha em cerca de metade dos mapas, perde na outra metade.** Por isso continua experimental e nunca entra sozinho. São poucos mapas: isto não ordena os modelos.
- **Limites:** valores próximos não provam que a superfície brilha certo; isso se olha na vista 3D. Recortes pequenos, nenhum mapa de um jogo, nada medido na placa.

**Cinza depois da compactação.** 406 mapas cinza do Poly Haven, gravados em BC1 e BC3: os três canais passam a diferir em até 4. Entre 99 texturas de cor, a menor diferença foi 8. Por isso um DDS conta como cinza até 4 (`upscale.GRAY`); os outros formatos, até 2.

## 44. BC4, BC5 e o alfa de BC3 com um gravador próprio
O diagnóstico do motor achou um erro maior que o do formato nos mapas de um e de dois canais. A causa era o gravador do Pillow, que não usa todos os oito valores de cada bloco. O motor agora grava esses blocos sozinho (`dds._values`). Medido em 24 mapas CC0 do [Poly Haven](https://polyhaven.com), recortes de 1024 pixels, no processador.

| Medida | Pillow | Motor | Mapas melhores |
| --- | ---: | ---: | --- |
| BC5, normais: ângulo médio de erro | 2,312° | 0,948° | 12 de 12 |
| BC4, valores: erro médio, de 255 | 1,823 | 0,769 | 12 de 12 |
| BC4, só ruído (o pior caso) | 19,2 | 7,0 | o melhor possível com esses extremos é 6,98 |

- Um canal de 4096 × 4096 leva 0,8 s.
- Isto é o erro da **compactação**. Ele se soma ao que o modelo faz e não diz nada sobre a beleza.
- A cor em BC1 e BC3 continua com o gravador do Pillow: 3,47 de erro contra 2,94 do etcpak na mesma imagem. É uma melhoria possível, ainda não feita (`bc1-writer`).
- **Limites:** nenhum mapa de um jogo, e nenhum jogo leu estes arquivos.

## 45. Palavras que as correções ensinam
Depois de duas ou mais correções com o mesmo sentido, uma palavra do nome passa a sugerir esse sentido no mesmo jogo. Medido com os nomes de 880 materiais públicos do Poly Haven: uma parte é “corrigida” com a resposta verdadeira, e o resto é perguntado.

| Com 10% corrigidos | Em aberto que ganharam resposta | Certas |
| --- | ---: | ---: |
| Material | 31,3% | 98,8% |
| Objeto | 16,3% | 91,0% |

- Uma palavra que contradiz outra resposta é descartada. Sem essa regra, o acerto caía para 93,3% e 86,6%.
- A resposta fica como provável, nunca como certa, e diz a palavra que a deu (`same-word`).
- **Limites:** os nomes do Poly Haven são descritivos. Códigos como `c1004` ensinam por pasta, não por palavra. Nenhum jogo foi medido.

## 46. Números de 16 bits: quanto a imagem muda
Uma imagem nossa, de tijolos com granulado, 32 pixels para 128, no processador, com `bf16` contra `fp32`. Diferenças de 255.

| Modelo | Média | Maior | Em `fast`, na placa |
| --- | ---: | ---: | --- |
| UltraSharp V2 | 0,08 | 1 | `bf16` |
| PBRify V4 | 0,13 | 2 | `bf16` |
| PBRify SPAN V4 | 0,26 | 2 | `fp16` |
| RealisticRescaler | 0,60 | 4 | `fp16` |

- **Limites:** uma imagem pequena. O processador só imita esses números: **nenhum tempo foi medido**, e `fp16` nos dois últimos só roda na placa. Falta a etapa `speed` na RTX 5070 (TESTES_REAIS 6u).

## 47. Os quatro modelos em ONNX, o passo antes do TensorRT
Exportados com as versões que o chaiNNer 0.26.1 fixa (PyTorch 2.7.0, Spandrel 0.4.1, ONNX 1.16.0), no processador, e comparados com o PyTorch no ONNX Runtime. Diferenças de 255.

| Modelo | Tile | Média | Maior | Exportar | Memória | Operações |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| PBRify V4 (DAT2) | 256 | 0,00005 | 0,0005 | 177 s | 3,5 GB | 34.266 |
| UltraSharp V2 (DAT2) | 64 | 0,0001 | 0,002 | 29 s | | 17.218 |
| PBRify SPAN V4 | 512 | 0,00005 | 0,0004 | 9 s | 1,5 GB | 81 |
| RealisticRescaler (ESRGAN) | 128 | 0,0006 | 0,055 | | | |
| RealisticRescaler (ESRGAN) | 512 | 0,0001 | 0,006 | 214 s | 3,6 GB | 1.190 |

- A exportação não perde nada que se veja. O que mudar na imagem virá de BF16, de FP16 ou do TensorRT.
- Com tamanho livre, como o nó do chaiNNer exporta, o DAT2 também acerta em outros tamanhos (16 e 64 pixels), com 41.077 operações.
- **Limites:** nenhuma engine do TensorRT foi criada, porque falta uma placa NVIDIA. O UltraSharp V2 não foi comparado em 256. Nenhum tempo daqui vale para a RTX 5070.

## 48. Quando uma engine está diferente demais
Medido com os modelos reais, no processador, em tiles de 64 pixels com 16 em comum, sobre imagens feitas pelo teste. Diferenças de 255, contra o mesmo modelo em FP32.

| Caso | Média | Pior quadrado | Linha | Cor |
| --- | ---: | ---: | ---: | ---: |
| PBRify V4 em BF16 | 0,14 a 0,26 | 0,22 a 0,68 | 0,17 a 0,52 | até 0,23 |
| Outro modelo no lugar | 3,5 ou mais | 8,5 ou mais | 13,7 ou mais | |
| Tiles com 1 pixel em comum, e não 16 | 0,09 | 1,17 | 1,9 | |
| Vermelho e azul trocados | 29 | | | |
| **Limite escolhido** | **1,0** | **3,0** | **1,5** | **0,5** |

- A média não vê uma emenda ruim: 0,09 parece ótimo. Por isso existe a medida da linha.
- O PBRify V4 em tiles já difere da imagem inteira em 0,36 a 0,45 de média, mesmo em FP32. Isso é do modelo. Por isso a engine é comparada com FP32 cortado nos mesmos lugares.
- **A conferência inteira no chaiNNer real:** o PBRify SPAN V4 em tiles de 128 no chaiNNer 0.26.1 real e a mesma conta feita pelo motor diferem no máximo 0,004 no pior quadrado e 0,003 na pior linha ([execução 53251805419](https://github.com/reverseai001/reverseforge-ai/actions/runs/53251805419), no processador). Isso confere chain, bordas e junção. Não prova que os cortes caem nos mesmos pontos: o SPAN quase não depende deles, e o nó do TensorRT, que usa tiles exatos, não rodou aqui.
- **Limites:** o BF16 é o do PyTorch no processador, e não o do TensorRT. Os limites podem precisar de ajuste depois da primeira comparação na RTX 5070, com motivo escrito.

**Na RTX 5070, medido pelo dono em 02/01/2027:** uma imagem de 256×256 com o PBRify V4 levou 11 s no TensorRT BF16 e cerca de 1 s no PyTorch. Inclui carregar e gravar; as etapas não foram separadas.

## 49. Quando uma textura sem final no nome pode ser cor
Pergunta: os pixels provam que uma textura é cor? Medida: a menor correlação entre dois canais (`upscale._alike`). Em uma foto, luz e sombra mexem em todos os canais juntos; em um mapa combinado, cada canal é uma figura. Texturas públicas CC0 com resposta conhecida; cinza puro fica sem medida.

| Limite | Cores aceitas, de 199 | Combinados aceitos, de 100 | Normais aceitos, de 200 |
| --- | --- | --- | --- |
| 0,5 | 169 | 2 | 18 |
| 0,7 | 160 | 0 | 5 |
| **0,8** | **150** | **0** | **1** |
| 0,9 | 115 | 0 | sem medida |

- O único normal que passa em 0,8 (0,887) também não é reconhecido pelos vetores. Sem final no nome, ele seria tratado como cor: 1 em 200. A amostra rotulada existe para achar casos assim.
- Uma em quatro cores não passa. Sem outra prova, ela fica desconhecida e mantém o original. É o preço escolhido.
- **Limites:** texturas públicas e sem compressão de jogo. Um specular colorido do FFXII não estava no teste; ele tem final no nome.

## 50. Modelos que olham texturas: o que acertam em figuras públicas
2.889 figuras de três fontes, com hash, em `benchmarks/vision-set.json`. Resultado inteiro em `benchmarks/results/vision-1.json`. Para repetir: `scripts/vision-set.py get PASTA` e `scripts/bench-vision.py see` e `tell`.

| Uso | Fonte | Figuras |
| --- | --- | ---: |
| Aprender | ambientCG (CC0) | 908 |
| Calibrar os limites | Poly Haven (CC0), uma parte | 345 |
| Medir | Poly Haven, outra parte | 452 |
| Calibrar e medir, metade cada, pelos nomes | 0 A.D., jogo livre (CC-BY-SA 3.0; as figuras não estão no repositório) | 1.184 |

Todas as tabelas usam 128 pixels em BC1, como em um jogo antigo. Cobertura / acerto do que foi respondido, em %.

**Só com os exemplos públicos, sem ninguém rotular.** Material:

| Modelo | Outro autor (452) | Jogo (79) | Deu material a figuras sem material (165) |
| --- | ---: | ---: | ---: |
| DINOv2 small | 28 / 98 | 19 / 100 | 6 |
| DINOv2 base | 0 / sem medida | 11 / 100 | 2 |
| DINOv3 small | 20 / 98 | 22 / 94 | 3 |
| DINOv3 base | 23 / 96 | 22 / 82 | 3 |
| SigLIP 2 base, com exemplos | 24 / 98 | 28 / 95 | 1 |
| SigLIP 2 base, com frases, como era antes | 28 / 99 | 3 / 100 | 5 |

- No jogo são de 9 a 22 respostas por modelo. Os 100% podem ser 65% a 80% na verdade.
- Só pedra e planta passam nos limites. Metal, tecido, couro, terra e areia ficam sem resposta.
- **Limites calibrados em um autor só não serviriam:** dariam 50% a 60% de cobertura, com 93% de acerto em outro autor, mas só 61% a 77% no jogo. Por isso cada limite precisa valer também em uma parte do jogo.

**Com 30 figuras rotuladas, escolhidas por `pick`.** Média de cinco sorteios; as figuras que medem têm outros nomes:

| Modelo | Objeto, jogo | Material, jogo | Material, outro autor |
| --- | ---: | ---: | ---: |
| DINOv2 small | 68 / 97 | 8 / 93 | 32 / 97 |
| DINOv2 base | 58 / 98 | 13 / 96 | 26 / 97 |
| DINOv3 small | 74 / 98 | 5 / 94 | 25 / 94 |
| DINOv3 base | 70 / 98 | 6 / 95 | 25 / 97 |

- **Escolher rende mais que sortear:** com 30 figuras sorteadas, o DINOv2 small cobre 51% dos objetos, e não 68%. Com 60 escolhidas, 72%; o DINOv3 small, 81%.
- **Responder sempre** daria de 85% a 89% de acerto em objeto e de 54% a 61% em material no jogo. Calar é o que mantém o acerto.
- **A segunda opinião dos exemplos públicos** foi o que salvou o material. Sem ela, com 30 figuras, o DINOv2 small acertava 75% no jogo: o que ainda não tinha exemplo virava a palavra mais próxima.

**Escolha:** DINOv2 small é o padrão. O base tem quatro vezes o tamanho, metade da velocidade, e cobre menos objetos. O DINOv3 small, se a pessoa aceitar a licença, leva a palavra de objeto, com 5 a 8 pontos a mais de cobertura e o mesmo acerto. Em material ele não trouxe ganho, e os exemplos públicos dele, usados nesta medida, não são distribuídos: no motor, ele só leva material ao que é quase igual.

**Velocidade no processador** (4 núcleos, com outros trabalhos rodando): de 2,4 a 6,6 figuras por segundo. Memória da placa e velocidade na RTX 5070: seção 52.

**Limites desta medida:**
- As regras de propagação foram escolhidas olhando o Poly Haven e o 0 A.D. Os números de "30 figuras" são, portanto, um pouco otimistas.
- Os rótulos do 0 A.D. vieram dos nomes e das pastas do jogo, não de uma pessoa.
- Nenhum jogo comercial foi medido. O acerto no FFXII só sai da sua amostra (TESTES_REAIS 6w).

## 51. Qwen3-VL 4B: o que ele acerta quando responde
Q4_K_M no llama.cpp b13895, no processador do GitHub ([execução](https://github.com/reverseai001/reverseforge-ai/actions/runs/53268463216)). 159 figuras que não ajustaram nada. Só conta a resposta igual nas duas perguntas, com as opções em outra ordem.

| Pergunta | Figuras | Cobertura | Acerto | Margem |
| --- | ---: | ---: | ---: | --- |
| Material, outro autor | 69 | 68% | 62% | 47% a 74% |
| Submaterial, outro autor | 39 | 54% | 52% | 32% a 72% |
| Objeto, jogo | 90 | 76% | 44% | 33% a 56% |
| Material, jogo | 5 | 60% | 3 de 3 | pouco demais |

- **Não serve como resposta.** O motor mostra o que ele diz como sugestão, na coluna `revisar`, e a textura continua desconhecida.
- Quando os exemplos públicos apontam o mesmo material, o acerto sobe só para 72% (18 de 25).
- Na primeira medida, com 99 figuras e a pergunta antes da imagem, o acerto em material foi de 42%. A forma da pergunta foi então comparada em 36 figuras do ambientCG, que não medem: pergunta primeiro, 15 de 23; imagem primeiro, 17 de 21; descrever antes, 16 de 21.
- 24 segundos por figura no Linux, sem placa.
- **Limites:** o 8B não foi medido. Nenhum tempo ou memória vale para a RTX 5070.

## 52. Reconhecimento visual na RTX 5070, no FFXII real
Medido pelo dono em 02/01/2027, na primeira rodada da [6w](TESTES_REAIS.md). PyTorch 2.9.1+cu128, CUDA disponível, os dois modelos na NVIDIA RTX 5070, em FP16 (o que `texture_eyes.Eye` usa em qualquer placa).

| Modelo | Imagens | Imagens por segundo | Lote | Pico na placa |
| --- | ---: | ---: | ---: | ---: |
| DINOv2 small | 9.128 | 1.206,8 | 128 | 366 MB |
| DINOv3 small | 9.128 | 1.289,2 | 128 | 298 MB |

- 2.099 modelos 3D do jogo lidos, 33.792 texturas na etapa de pixels, 9.128 imagens diferentes para os modelos visuais.
- 60 figuras escolhidas representam 3.721 das 10.018 texturas sem resposta (37%).
- **Conta feita com esses números:** o modelo trabalha cerca de 7,6 s (DINOv2) e 7,1 s (DINOv3) em todo o jogo. A velocidade conta só `Eye.see`: normalização, envio à placa, cálculo e volta. Leitura, decodificação, preparo e armazenamento ficam fora dela.
- **Decisão:** PyTorch continua. TensorRT e ONNX Runtime não entram no reconhecimento: mesmo um cálculo instantâneo pouparia uns 15 s.
- **Ainda não medido:** o tempo de cada outra etapa (6y), FP32 e BF16, e o **acerto**, que depende dos rótulos. Velocidade não diz nada sobre precisão.

**O que se sabe das outras etapas vem só da VM** (4 núcleos, processador, BC3 próprio, milissegundos por textura) e serve para saber onde procurar, não como desempenho do computador do dono:

| Lado | Abrir o `.phyre` | SHA-256 | Medir pixels (`_facts`) | Decodificar | Preparar |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 256 | 0,2 | 0,2 | 20,1 | 1,0 | 2,0 |
| 512 | 0,2 | 0,8 | 20,2 | 2,8 | 4,6 |
| 1024 | 0,6 | 3,1 | 35,0 | 10,5 | 7,9 |

O suspeito é a medida dos pixels, feita no processador uma vez por textura. Também se vê no código que cada modelo lê e decodifica de novo as mesmas imagens, na ordem do SHA-256. `reverseforge/texture_fast.py` lê uma vez para todos; na VM deu os mesmos vetores (cosseno 1,0 em 43 imagens). O motor ainda não o usa.
