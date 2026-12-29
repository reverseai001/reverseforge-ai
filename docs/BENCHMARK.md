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

O destino está sempre sem símbolos; os pares completos estão em `benchmarks/results/engine-cycle-1-pairs.json`. O BinDiff acha um pouco mais entre as duas versões do zlib. **Ainda não medido:** as perguntas depois de trazer os nomes, e o BinDiff nos programas não vistos. Limites: uma função embutida em outra não tem par, e funções pequenas parecidas podem ser trocadas.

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
| zlib | 7 de 8 | 73% | **71 de 454** | 59% |
| Lua | 29 de 33 | 92% | 55 de 1090 | 67% |
| tinyxml2 | 15 de 16 | 80% | 5 de 421 | 48% |

- O resto dos campos cobre vários campos pequenos de uma vez ou só parte de um; 52 dos 86 inexatos do tinyxml2 saem marcados como duvidosos; no zlib só 18 de 122 e na Lua 6 de 88. Ou seja, a falta de marca não garante o campo.
- **Um tipo sai em vários pedaços** (4 a 6,5 por tipo): o motor não sabe que dois ponteiros mostram o mesmo tipo. O tamanho total quase nunca é conhecido, e os nomes nunca são.
- **Classes C++ do tinyxml2, O2 sem símbolos:** 16 de 16 classes, 12 de 12 heranças e 173 de 173 funções virtuais, nenhuma errada. Só o RTTI do GCC foi medido; sem RTTI, ou com o compilador da Microsoft, nada foi medido.

## 6. Bibliotecas conhecidas
`library-make` grava uma referência feita de um programa com símbolos; `library-find` procura as funções dela em outro programa. Medido com `scripts/bench-library.py`: dois programas nossos que embutem zlib e cJSON, ou LZ4, compilados de vários modos e sem símbolos. A referência vem de outro programa, feito com GCC O2. Números em `benchmarks/results/library-2.json`.

| Programa | zlib 1.3.1 + cJSON: certas de quantas, erradas | zlib 1.2.11 | LZ4, não visto antes |
| --- | --- | --- | --- |
| GCC O2, como a referência | 151 de 220, 0 | 97 de 126, 0 | 98 de 156, 0 |
| GCC O1 | 98 de 219, 0 | 75 de 125, 0 | 49 de 154, 1 |
| GCC O3 | 99 de 209, 0 | 78 de 121, 0 | 66 de 148, 2 |
| GCC Os | 82 de 219, 0 | 74 de 125, 1 | 44 de 154, 4 |
| Clang O2 | 58 de 208, 0 | 57 de 117, 0 | 23 de 146, 2 |

- **Falsos positivos:** em seis programas que não têm a biblioteca (Lua, tinyxml2, pugixml, lz4, cJSON, zlib), nenhuma biblioteca foi dada como presente e nenhuma função recebeu nome.
- **O que falta:** com Os e Clang a cJSON não foi reconhecida; o zlib foi. Fora do mesmo compilador e nível, mais da metade das funções costuma ficar sem nome.
- **Erros:** quase todos entre funções irmãs da mesma biblioteca, como `LZ4_decompress_safe` e `LZ4_decompress_safe_withSmallPrefix`.
- **Custo:** 0,1 a 2,4 s por programa, depois da análise do Ghidra. Uma referência tem de 23 a 620 kB.
