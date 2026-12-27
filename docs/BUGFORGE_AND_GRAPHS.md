# v1.1 — referências cruzadas, grafo e BugForge inicial

## Ghidra com referências

```sh
reverseforge decompile inputs/alvo-autorizado --ghidra-home /caminho/ghidra --authorized --out runs/ghidra --max-functions 100
reverseforge callgraph runs/ghidra --out runs/graph --authorized
reverseforge prepare runs/ghidra --out runs/packet --authorized
```

A exportação de cada função inclui referências estáticas de instruções a chamadas e dados, até 4096 instruções e 64 referências por função. Distingue call, computed_call, unresolved_call e data. O grafo associa entradas exatas de funções exportadas e sinaliza alvos fora da exportação. A exportação anterior sem referências aparece como parcial, não como ausência de chamadas. `callgraph.json` inclui nós, arestas, estados, contagem de referências e hash do arquivo original; `calls.dot` contém apenas chamadas com ambos os nós exportados. O pacote de evidências v0.3 inclui até oito referências por função com indicação de truncamento, para revisão por IA. Pseudocódigo, nomes e referências são evidências estáticas inferidas pelo Ghidra, não traço de execução, prova de tipos, recuperação de código original ou equivalência. Chamadas dinâmicas e indiretas podem faltar. Consulte [Ghidra Listing](https://ghidra.re/ghidra_docs/api/ghidra/program/model/listing/Listing.html) e [RefType](https://ghidra.re/ghidra_docs/api/ghidra/program/model/symbol/RefType.html).

## BugForge

```sh
reverseforge bug-demo --out runs/bug-demo
reverseforge bug-review runs/bug-demo/before.json runs/bug-demo/after.json --out runs/review --authorized
```

O demo compila e executa somente os dois exemplos C originais versionados (um com bug intencional de pontuação negativa, outro com correção). Cinco entradas conhecidas têm expectativas independentes e fixas. Verifica que a entrada negativa falha antes e passa depois, além das quatro entradas que já funcionavam.

Para projeto autorizado real, gere os relatórios JSON no ambiente de teste adequado, seguindo formato do exemplo: `schema_version: 1`, `source_sha256` hex, `cases` (IDs únicos, lista de argumentos, expected e observed com exit/stdout/stderr). Use mesma versão do harness e mesmos casos/expectativas antes e depois. A ferramenta rejeita mudanças nos casos e expectativas, distingue fixed, regression, still_failing, unchanged_pass e registra SHA-256 dos relatórios. Não executa binários ou propostas importadas. Relatórios importados são declarações, não atestados de teste. O resultado candidate_fix significa que pelo menos uma falha observada foi corrigida e todos os casos posteriores passaram; não prova ausência de outros bugs.

Saídas `bug-review.json` e `feedback.json` podem ser anexadas ao ledger da tarefa sob runs/ e analisadas por outro agente. O feedback separa evidências dos problemas restantes e limitações; não chama as APIs nem modifica código automaticamente. Faça revisão independente, compile e teste em ambiente autorizado e preserve o teste regressivo. Não compartilhe resultados sensíveis no motor público.

## Limites

Real-ESRGAN real, análise dinâmica, recuperação de estruturas completa, angr/Z3, renderização e SDKs comerciais ainda não foram validados. A v1.1 não faz reparo automático ou testes sobre executáveis de terceiros. Smoke testa somente fixtures originais.

[Validação na nuvem](https://github.com/reverseai001/reverseforge-ai/actions/runs/52142862906): 103 testes; Ghidra 12.2 real verificou chamada main → transform e referências de dados; demo C original reproduziu uma falha e corrigiu-a, com cinco casos aprovados sem regressão. Nenhum alvo real de terceiro testado.
