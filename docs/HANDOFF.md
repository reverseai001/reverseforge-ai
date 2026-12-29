# Continuidade entre sessões e contas

Leia primeiro a [visão](VISION.md). Esta página diz onde o trabalho parou. Atualize e envie ao GitHub em cada etapa importante; uma sessão pode acabar sem aviso.

## Agora (29/12/2026)
- **Versão pronta:** 5.1.0, validada no GitHub, à espera do teste no computador do dono. O plano de 29/12/2026 está todo escrito. O dono aprovou o visual das telas novas da 4.8 à 5.1 em 29/12/2026 (referências de android, reverse, accounts e workers trocadas). **Nova prioridade do dono, 29/12/2026: aprofundar o motor**, não a janela. O estado está em **Retome aqui**, logo abaixo.
- **Branch mais nova:** `claude/v460-integrations`, criada a partir de `claude/v450-tools-and-research`. A 4.6.0 termina no commit `58a3dba`, a 4.7.0 no `480ddf9`, a 4.8.0 no `deb95f4`, a 4.9.0 no `2282cae`, a 5.0.0 no `f4a9039`, a 5.1.0 no `97af48b`; tudo na mesma branch, porque o dono só autorizou o envio para ela.
- **Pedidos do dono:** issues #63 a #69 (4.6) e #71 a #74 (novas), abertas até ele testar. Cada uma tem comentários com o que foi feito e como foi testado.
- **Último instalador com validação completa:** 5.1.0, [execução 52539638456](https://github.com/reverseai001/reverseforge-ai/actions/runs/52539638456), commit `97af48be867b0ac9abd2e41731c8f9941e32e405`, artefato `studio-installer-windows`, até 05/01/2027. SHA-256 `e518588b1d5218f7b0ef480f0c4e3a97bbc4094ff4d6785da041689f9acd05fd`.
- **`main` está em 3.1.2** (`9bbde5e`). Não comece trabalho novo a partir dela enquanto os PRs abaixo estiverem abertos.

## Retome aqui: ciclo do motor (em andamento)
Pedido do dono de 29/12/2026, que vale acima do plano antigo mais abaixo. Números, método e decisões: [BENCHMARK.md](BENCHMARK.md).

**Pronto e enviado**
1. Linha de base da 5.1.0: `3b15979`.
2. Inícios de função e listas completas: `8342f7b`, em `reverseforge/ghidra_scripts/RFExport.java`.
3. Assinaturas e comparação de duas análises: `be16ee0`, em `RFSign.java`, `reverseforge/match.py`, comando `match-runs`, `tests/test_v540.py`.
4. Pilotos da issue #29, executados de verdade, e o roadmap com a coluna **Real state**.

**Não verificado**
- Conjunto inteiro do motor no Linux: `TESTS_OK`, 88 módulos, 1328 testes, 32 ignorados. Falta o Windows e a janela depois destas mudanças.
- `scripts/verify-ghidra.sh`, com a parte nova (`examples/unwind.c`), passou aqui com o Ghidra 12.2 real; no GitHub ainda falta.
- Nada deste ciclo está no instalador: a versão continua 5.1.0 e o instalador validado é anterior a ele.

**Próximos passos, nesta ordem**
1. Confira as execuções disparadas no commit `fffef71`: [ReverseForge checks 52554620556](https://github.com/reverseai001/reverseforge-ai/actions/runs/52554620556) e [Ghidra integration smoke test 52554623731](https://github.com/reverseai001/reverseforge-ai/actions/runs/52554623731). Corrija o que falhar.
2. A medição completa já está em `benchmarks/results/engine-cycle-1.json` e `engine-cycle-1-pairs.json`. Falta repetir a etapa `compile`. Não ajuste o comparador aos pares de lz4 e pugixml: eles são a prova independente.
3. Medir as perguntas de novo depois de `match-runs --named`. É onde o ganho para os agentes deve aparecer, e ainda não foi medido.
4. Execuções no GitHub: **ReverseForge checks** e **Ghidra integration smoke test**, na branch.
5. Tarefa seguinte: `evidence-ir`, depois `struct-recovery` e `library-functions` ([ROADMAP.md](ROADMAP.md)). ModForge e Android voltam depois disso.
6. No fim do ciclo, o dono pediu um relatório com 8 itens: linha de base, upstreams testados, comparação, capacidade implementada, testes reais e simulados separados, limites, commits e próxima tarefa.

**Regras do dono para este ciclo:** nada de versões só visuais, abas sem capacidade nova, provedores de IA novos sem necessidade ou catálogos sem piloto. A janela só muda para expor uma capacidade nova do motor. Não integrar PRs à `main`, não reescrever o histórico, não usar serviços pagos nem contas sem autorização, não apresentar simulação como teste real.

As análises e ferramentas dos pilotos ficaram na máquina temporária da sessão e se perdem com ela. Tudo se refaz com os comandos de BENCHMARK.md.

## PRs abertos, na ordem de integração
| PR | Conteúdo | Base hoje | Teste no GitHub |
| --- | --- | --- | --- |
| #51, #52 | Documentos; teste da RTX 5070 | `main` | só documentos |
| #53 | 3.2.0, workers na nuvem | `main` | passou, 52367193763 |
| #54 | 3.3.0, equipe de IA | `main` | passou em `cb532de`; o último commit (correção em 3 arquivos) foi testado dentro do #57 |
| #55 | 3.4.0, ferramentas e ambientes | #54 | não teve execução própria; testado dentro do #57 |
| #56 | 3.4.1, divisor do comparador | #55 | passou em `c7b2402`; a mesma correção do #54 foi testada dentro do #57 |
| #57 | 3.5.0, arquivos e dispositivo | #56 | passou, 52379449759 |
| #58 | 3.6.0, dados do projeto para agentes | #57 | passou, 52379882232 |
| #59 | 3.7.0, Builds & releases | #58 | passou, 52384420042 |
| #60 | 3.8.0, conversas e contas | #59 | passou, 52384417082 |
| #61 | 3.9.0 a 4.4.0 | #60 | passou, 52416435588 |
| #62 | 4.5.0 | #61 | passou, 52430424169 |
| #70 | 4.6.0 a 4.9.0, 5.0.0 e 5.1.0 | #62 | passou, 52452215545, 52464408253, 52517775237, 52529314269, 52533627446 e 52539638456 |

**Conferido em 29/12/2026:** cada branch contém a anterior, nenhum PR tem conflito nem comentário. Uma simulação local da integração, nesta ordem, terminou com arquivos idênticos aos da branch do #61.

**Como integrar** (decisão do dono, depois do bloco A de [TESTES_REAIS.md](TESTES_REAIS.md)):
1. Na ordem da tabela, sempre com **Create a merge commit**. Com *Squash* ou *Rebase*, os PRs seguintes passam a ter conflitos.
2. A partir do #55, mude a base do PR para `main` antes de integrar. Sem isso, ele entra na branch do PR anterior, e não na `main`.
3. Não apague nenhuma branch antes do fim. Depois do #61, rode **ReverseForge checks** na `main`.

**Fora da sequência:** #40 já está inteiro na `main` e pode ser fechado. #35 tem só dois documentos de desenho que não estão em lugar nenhum da `main` (`docs/STUDIO_DESIGN.md`, `docs/studio-preview.html`); não tem conflito, e o dono decide se quer guardá-los.

## Testes da 5.1.0
Só o que rodou de verdade.

| Teste | Resultado |
| --- | --- |
| Motor, no GitHub | 1322 testes em 87 módulos, OK; ignorados: 21 no Linux e 37 no Windows (ferramentas ausentes ou do outro sistema) |
| Janela em um navegador, com o motor real; agentes, sites, lojas, Google e PresentMon simulados | 84 testes no Linux; `UI_OK` também no Windows |
| Visual | 16 páginas, `VISUAL_OK`, com o limite de 13% que o dono definiu em 29/12/2026. As imagens de referência não mudaram |
| Linux e Windows do GitHub, Python 3.11, 3.12 e 3.13, com o instalador | todos os trabalhos passaram, [execução 52539638456](https://github.com/reverseai001/reverseforge-ai/actions/runs/52539638456) |
| Atualização por cima da 5.0.0 e da 4.8.0, com os instaladores, no Windows do GitHub | nada se perdeu, execuções [52542500254](https://github.com/reverseai001/reverseforge-ai/actions/runs/52542500254) e [52542535607](https://github.com/reverseai001/reverseforge-ai/actions/runs/52542535607) |
| Antigravity real, instalado no Windows do GitHub, com um modelo simulado e sem conta | 20 verificações, [execução 52533305732](https://github.com/reverseai001/reverseforge-ai/actions/runs/52533305732) |
| Projeto Android criado pela janela e compilado de verdade | passou, [execução 52521660574](https://github.com/reverseai001/reverseforge-ai/actions/runs/52521660574); nenhum aparelho nem emulador foi usado |
| Pergunta `/usage` ao Claude Code real, sem conta | não chamou nenhum modelo e gastou zero tokens |
| Studio 5.1.0 no computador do dono; conta do Antigravity; mod em um jogo real; limites de uma assinatura real, backup no Google Drive real, restauração em outro computador | **não testado** |

A 5.0.0 passou inteira na [execução 52533627446](https://github.com/reverseai001/reverseforge-ai/actions/runs/52533627446). A 4.9.0 passou inteira na [execução 52529314269](https://github.com/reverseai001/reverseforge-ai/actions/runs/52529314269). A 4.8.0 passou inteira na [execução 52517775237](https://github.com/reverseai001/reverseforge-ai/actions/runs/52517775237). A 4.7.0 passou inteira na [execução 52464408253](https://github.com/reverseai001/reverseforge-ai/actions/runs/52464408253). A 4.6.0 passou inteira na [execução 52452215545](https://github.com/reverseai001/reverseforge-ai/actions/runs/52452215545). A 4.5.0 passou inteira na [execução 52430424169](https://github.com/reverseai001/reverseforge-ai/actions/runs/52430424169). A 4.4.0 passou inteira na [execução 52416435588](https://github.com/reverseai001/reverseforge-ai/actions/runs/52416435588). Falhas antigas, com causa e correção, estão em [STATUS.md](STATUS.md).

## Esperando o dono
1. Testar a versão instalada, na ordem de [TESTES_REAIS.md](TESTES_REAIS.md), e devolver a tabela do fim da página.
2. Integrar os PRs.

O visual da página **Diagnóstico** e do painel de desenvolvimento foi aprovado em 29/12/2026 e tem imagem de referência. As imagens das outras 14 páginas não mudaram. Desde 29/12/2026 o dono aceita até 13% de diferença por página em relação à imagem aprovada; acima disso, peça aprovação. As imagens de referência não são trocadas sem ele.

## Para retomar
1. Parta do topo de `claude/v460-integrations`.
2. Leia os resultados do dono antes de começar. Uma falha dele vem antes de função nova.
3. Siga o plano abaixo, uma etapa por vez, com teste, commit, push e comentário na issue.

## Plano pedido em 29/12/2026
O dono testou a 4.4 e abriu as issues #71 a #74. A ordem dele é estabilidade, continuidade, armazenamento e cotas antes dos laboratórios. Os critérios de cada etapa estão na coluna "Note" do [ROADMAP.md](ROADMAP.md).

| Versão | Etapas, nesta ordem | Issues |
| --- | --- | --- |
| 4.7 | `project-backup`, `backup-automatic`, `checkpoint-live`, `continuity-proof`, `lifecycle-logs`, `lifecycle-tasks`, `lifecycle-projects`, `quota-sources` | #71, #73, #69 |
| 4.8 | `team-simple`, `context-economy`, `studio-large-projects`, `measure-by-task`, `cloud-explained`, `agent-general-chat`, `studio-scale` | #63, #69, #67, #66 |
| 4.9 | `tool-registry`, `studio-cli-parity`, `reverse-guided`, `android-guided`, `texture-folder`, `texture-batch` | #74, #72 |
| 5.0 | `texture-model-benchmark`, `texture-sample-review`, `texture-request`, `texture-tool-adapters`, `agent-antigravity`, `modernization-advice` | #72 |
| 5.1 | `central-flow` | |

**4.7:** pronta e validada no GitHub. **4.8, estado:** `team-simple`, `studio-large-projects`, `context-economy`, `measure-by-task`, `cloud-explained`, `agent-general-chat` e `studio-scale` prontas. **4.9, estado:** `tool-registry` pronta (`reverseforge/registry.py`, `toolsDrawer` em `studio/ui/pages.js`, `tests/test_v500.py`); `studio-cli-parity` pronta, menos a página Android, que vai com `android-guided` (`modinventory.starts`, `studio/ui/inventory.js`, `tests/test_v501.py`); `reverse-guided` pronta (`reverseforge/guide.py`, `studio/ui/guide.js`, `tests/test_v502.py`); `android-guided` pronta (`reverseforge/android_app.py`, `studio/ui/androidapp.js`, `tests/test_v503.py`); `texture-folder` e `texture-batch` prontas (`reverseforge/texture_sets.py`, `reverseforge/texture_runs.py`, `studio/ui/texturesets.js`, `tests/test_v510.py`, `tests/test_v511.py`). **5.0 e 5.1:** prontas e validadas no GitHub (`tests/test_v520.py`, `test_v521.py`, `test_v530.py`). A seguir: o que o dono achar no teste, e só depois as tarefas `todo` do roadmap. Detalhes e limites em [STATUS.md](STATUS.md).

Já existe e não deve ser refeito: checkpoints, pausa, troca de agente e travas (`teams.py`, `checkpoints.py`); envio de arquivos e resultados ao Drive (`drive.py`, `moves.py`); planos de remoção de arquivos e resultados (`filecare.py`); classificador, modelos, blocos e DDS de texturas; motor de Android e de engenharia reversa.

Os [requisitos permanentes](VISION.md) do dono valem para todas. Detalhes e dependências em [ROADMAP.md](ROADMAP.md).

## Onde está o código novo
- 5.1: `workroad.py` (o próximo passo de um trabalho, lido do que o projeto já registrou), cartão `road` em `studio/ui/workshop.js`, `tests/test_v530.py`.
- 5.0: `antigravity.py` (programa `agy` pelo Agent Client Protocol; `scripts/verify-antigravity.py` usa o programa real com um modelo simulado), `modernize.py` (o que dá para modernizar em um jogo), `texture_runs.compared`, `texture_sets.wish`, [TEXTURE_TOOLS.md](TEXTURE_TOOLS.md), `tests/test_v520.py`, `tests/test_v521.py`.
- 4.9.0: `registry.py`, `guide.py`, `studio/ui/guide.js`, `studio/ui/androidapp.js`, `texture_sets.py`, `texture_runs.py`, `studio/ui/texturesets.js`, `tests/test_v500.py` a `tests/test_v511.py`.
- 4.8.0: `teams.propose` (equipe e estimativa propostas por regras e pelas medidas do projeto), `studio/ui/teams.js` (`flowOf`, `nowOf`, janela da nova tarefa), `scripts/measure-studio.py` (projeto grande e janela parada), `artifacts._recorded`, `teams._lessen` (só o que é novo para cada agente), `scripts/measure-team.py`, `usage.py` (o que cada tarefa usou do computador), `cloud.ready` (o que falta para um worker na nuvem), `Register.general` e o nome `general` (conversas sem projeto), `Look` em `app.js` e o comando `zoom` da janela (tamanho e largura), `tests/test_v490.py` a `tests/test_v494.py`.
- 4.7.0: `backup.py` (backup do projeto inteiro em versões, para uma pasta ou para o Drive; classe `Backups` em `moves.py`), `tidy.py` (arquivar e excluir trabalhos e equipes, limpar a fila), `trash.py` (lixeira de projetos), checkpoint ao vivo em `teams.py` (`LIVE`, `_live`), limpeza de registros em `diagnostics.py`, `studio/ui/backup.js`, `studio/ui/tidy.js`, fonte e validade das cotas em `quota.told` e `agents.claude_usage`, `tests/test_v480.py` a `test_v484.py`.
- 4.6.0: `integrations`, `drive`, `modlibrary.py`, `modinstall.py`, `agentsetup.py`; `proof.py` e `proof_run.py` (testes dos agentes), `activity.py` (o que trabalha e o que espera), `startup.py` (início do worker), `modrepair.py`, `dotnet_links.py` e `studio/ui/repairs.js` (diagnóstico e correção de mods), `framecapture.py` (gravação com o PresentMon), `modinventory.py` (gerenciadores de mods), `packdraft.py` (sugestões do pacote), `usagelog.py` (consumo sem texto), `scripts/verify-update.py` (atualização por cima), `tests/test_v460.py` a `test_v469.py`.
- 4.5.0: `reverseforge/outline.py` (mapa de programas), `research.py` (pesquisa e cache), `choice.py` (ferramentas e motivos), `modbuild.py` (compilação), `archives.py` (7z e RAR), `studio/ui/research.js`, `tests/test_v450.py`, `tests/webfake.py`. A execução do plano é `workshop.carry`.
- Oficina: `reverseforge/workshop.py`, `survey.py`, `modcheck.py`, `studio/ui/workshop.js`, `tests/test_v400.py`.
- Jogos: `reverseforge/gamefind.py`, `games.py`, `compat.py`, `studio/ui/games.js`, `tests/test_v420.py`, `tests/gamesfake.py`.
- Diagnóstico: `reverseforge/diagnostics.py`, `studio/ui/diagnostics.js`, `studio/src-tauri/src/rescue.rs`, `tests/test_v430.py`. Uma parte nova do programa registra com `diagnostics.operation` ou `diagnostics.log`.
- Desenvolvimento persistente: `reverseforge/teams.py`, `checkpoints.py`, `quota.py`, `studio/ui/develop.js`, `tests/test_v440.py`. O estado de uma tarefa só muda com a trava dela, e uma mudança arriscada chama `_mark` antes.
- Tokens: `reverseforge/budget.py`, partes de `agents.py`, `chats.py` e `mcp_server.py`, `scripts/measure-context.py`, [TOKENS.md](TOKENS.md), `tests/test_v410.py`.

## Como verificar rápido
```bash
python scripts/run-tests.py                  # todos os testes do motor, um módulo por processo, cerca de 2 minutos
node studio/tests/ui.test.js                    # com Playwright, cerca de 2 minutos; ONLY="texto" roda parte
node studio/tests/visual.test.js
python scripts/verify-nexus-live.py --allow-network --others     # sites reais, 20 segundos
```
Os testes completos no Linux e no Windows, com o instalador, são a ação manual **ReverseForge checks** do GitHub.
