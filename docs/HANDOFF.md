# Continuidade entre sessões e contas

Leia primeiro a [visão](VISION.md). Esta página diz onde o trabalho parou. Atualize e envie ao GitHub em cada etapa importante; uma sessão pode acabar sem aviso.

## Agora (28/12/2026)
- **Versão:** 4.4.0, pronta para revisão. Inclui a oficina de mods (4.0.0), a economia de tokens (4.1.0), os jogos instalados (4.2.0), o diagnóstico (4.3.0) e o desenvolvimento persistente (4.4.0).
- **Em andamento:** nada. O próximo trabalho é a 4.5, abaixo.
- **Branch mais nova:** `claude/wonderful-galileo-402xrb`. Ela contém `claude/v390-mod-search` (`21fbefa`), que não precisa mais ser usada.
- **`main` está em 3.1.2.** Não comece trabalho novo a partir dela enquanto os PRs abaixo estiverem abertos.

## PRs abertos, na ordem de integração
| PR | Conteúdo | Base |
| --- | --- | --- |
| #51, #52 | Documentos; teste da RTX 5070 | `main` |
| #53 | 3.2.0, workers na nuvem | `main` |
| #54 | 3.3.0, equipe de IA | `main` |
| #55 | 3.4.0, ferramentas e ambientes | #54 |
| #56 | 3.4.1, divisor do comparador | #55 |
| #57 | 3.5.0, arquivos e dispositivo | #56 |
| #58 | 3.6.0, dados do projeto para agentes | #57 |
| #59 | 3.7.0, Builds & releases | #58 |
| #60 | 3.8.0, conversas e contas | #59 |
| #61 | 3.9.0 (até `c4b5c62`), 4.0.0 (até `edbc020`), 4.1.0 (até `874b9da`), 4.2.0 (até `652e007`), 4.3.0 (até `6323b69`; duas correções vieram junto da 4.4.0) e 4.4.0 | #60 |

A branch do #61 contém todos os commits dos outros. Em 28/12/2026, nenhum tinha conflito nem comentário aberto. A integração na `main` depende do dono.

## Testes da 4.4.0
Só o que rodou de verdade. A 3.9.0 passou inteira na [execução 52395758342](https://github.com/reverseai001/reverseforge-ai/actions/runs/52395758342).

| Teste | Resultado |
| --- | --- |
| Motor, Linux, Python 3.13 | 940 testes, OK, 9 ignorados (dependem do Windows ou de ferramentas ausentes) |
| Janela em um navegador, com o motor real; agentes, sites e lojas de jogos simulados | 49 testes, `UI_OK` |
| Visual | 14 páginas, `VISUAL_OK`, sem trocar nenhuma imagem de referência |
| Tamanho do contexto, com o Claude Code e o Codex reais e um servidor local | ver [TOKENS.md](TOKENS.md); não mede qualidade |
| 4.4.0 no Linux e no Windows do GitHub | em execução; anote aqui o resultado |
| 4.2.0 no Linux e no Windows do GitHub, com o instalador | [execução 52405626637](https://github.com/reverseai001/reverseforge-ai/actions/runs/52405626637), commit `652e007`: tudo passou, com `WINDOW_OK` e `VISUAL_OK` no Windows. Instalador 4.2.0 no artefato `studio-installer-windows` (até 2027-01-04), SHA-256 `b3fa1305dff8a8c5340a83b0f91b7b1b24a8e86b26275f437a3828b3a6dbd91b` |
| 4.1.0 no Linux e no Windows do GitHub, com o instalador | [execução 52402297719](https://github.com/reverseai001/reverseforge-ai/actions/runs/52402297719), commit `28054ec`: tudo passou, com `WINDOW_OK` e `VISUAL_OK` no Windows. Instalador 4.1.0 no artefato `studio-installer-windows` (até 2027-01-04), SHA-256 `ec76a12a866ae9879033c3463c7793a94ab99be30f51e34529768a34715cc4e6` |
| Studio instalado no computador do dono; oficina e perfis com agentes reais; **lojas de jogos reais** | **não testado** |

## Esperando o dono
1. Integrar os PRs na `main`.
2. Testar a versão instalada: [TESTES_REAIS.md](TESTES_REAIS.md), etapas 5c a 5h.

## Próximo trabalho
1. **4.5:** desenvolvimento direto, pesquisa delegada além de mods, cache de pesquisas, escolha de ferramentas, mais tipos de trabalho.
2. **4.6:** instalação controlada com backup, correção e atualização guiadas; Integrações e APIs, Google Drive na janela, downloads e biblioteca.
3. **4.7 e 4.8:** registro de ferramentas; modernização; Antigravity.
4. **5.0:** o fluxo central inteiro.

Os [requisitos permanentes](VISION.md) do dono valem para todas. Detalhes e dependências em [ROADMAP.md](ROADMAP.md).

## Onde está o código novo
- Oficina: `reverseforge/workshop.py`, `survey.py`, `modcheck.py`, `studio/ui/workshop.js`, `tests/test_v400.py`.
- Jogos: `reverseforge/gamefind.py`, `games.py`, `compat.py`, `studio/ui/games.js`, `tests/test_v420.py`, `tests/gamesfake.py`.
- Diagnóstico: `reverseforge/diagnostics.py`, `studio/ui/diagnostics.js`, `studio/src-tauri/src/rescue.rs`, `tests/test_v430.py`. Uma parte nova do programa registra com `diagnostics.operation` ou `diagnostics.log`.
- Desenvolvimento persistente: `reverseforge/teams.py`, `checkpoints.py`, `quota.py`, `studio/ui/develop.js`, `tests/test_v440.py`. O estado de uma tarefa só muda com a trava dela, e uma mudança arriscada chama `_mark` antes.
- Tokens: `reverseforge/budget.py`, partes de `agents.py`, `chats.py` e `mcp_server.py`, `scripts/measure-context.py`, [TOKENS.md](TOKENS.md), `tests/test_v410.py`.

## Como verificar rápido
```bash
python -m unittest discover -s tests            # cerca de 4 minutos
node studio/tests/ui.test.js                    # com Playwright, cerca de 2 minutos; ONLY="texto" roda parte
node studio/tests/visual.test.js
python scripts/verify-nexus-live.py --allow-network --others     # sites reais, 20 segundos
```
Os testes completos no Linux e no Windows, com o instalador, são a ação manual **ReverseForge checks** do GitHub.
