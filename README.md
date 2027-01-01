# ReverseForge AI

Reverse AI programs and games with mods.

Plataforma integrada de engenharia reversa, modding, modernização e desenvolvimento com agentes de IA, focada em software próprio ou autorizado e validação baseada em evidências.

**Comece por aqui:** [visão](docs/VISION.md) · [o que existe e o que falta](docs/FUNCIONALIDADES.md) · [roadmap](docs/ROADMAP.md) · [continuidade entre sessões](docs/HANDOFF.md)

## Começar agora (Linux / Codespaces)

Abra o repositório em Codespaces e, quando solicitado, reconstrua o contêiner para usar a configuração incluída. A execução dos testes iniciais é automática após montar o ambiente. O Ghidra não é instalado automaticamente.

Python 3.10+; GCC e binutils opcionais para o exemplo e ferramentas estáticas.
Não é necessário contratar APIs ou instalar dependências Python adicionais.

```bash
python -m unittest discover -s tests -v
mkdir -p inputs
gcc -O2 examples/demo.c -o inputs/demo
python -m reverseforge.cli analyze inputs/demo --authorized --external-tools --out runs/demo
```

O relatório JSON contém a identificação, hash SHA-256, resultados disponíveis das ferramentas e limites da análise. Os comandos não executam o arquivo analisado.

## Adaptador Ghidra experimental

Com uma instalação confiável do Ghidra e o Java exigido pela versão, use:

```bash
python -m reverseforge.cli decompile inputs/demo --authorized --ghidra-home /opt/ghidra --out runs/ghidra-demo --max-functions 50
```

O script Java exporta pseudo-C e metadados por função em JSONL. O adaptador foi validado com o Ghidra 12.2 real em uma execução do GitHub Actions: 19 funções exportadas, 19 bem-sucedidas, incluindo `main` e `transform` do exemplo original. Referência: https://ghidra.re/ghidra_docs/api/ghidra/app/decompiler/DecompInterface.html.

## Fluxo de colaboração

- Codex/GPT: leia AGENTS.md, faça alterações e teste em uma branch.
- Claude Code: leia CLAUDE.md, desenvolva adaptadores de análise.
- Gemini CLI: leia GEMINI.md, revise propostas e testes.
- Cada IA usa a integração autorizada pelo dono do repositório, sem compartilhar senhas. A v0.4 inclui sessões e chamadas opcionais individuais por API; colaboração manual não exige chaves.

## Arquitetura prevista

```
Arquivo autorizado -> Identificação -> Evidência estática
                  -> Ghidra / outros adaptadores (planejados)
                  -> Pacote de evidências / propostas independentes
                  -> Comparação textual / sintaxe / reparo (planejado)
                  -> Exportação e modding (planejado)
```

A versão atual implementa identificação, relatório, evidências, sessões de propostas e verificação de sintaxe opcional. Os testes comparam o comportamento somente de dois programas de exemplo originais, não de uma descompilação por IA. O adaptador Ghidra é experimental; integração REA, angr, Z3 e loaders de mods é parte da próxima fase, sem promessas de recuperação universal.

## Segurança e privacidade
Este repositório é público: publique apenas código original destinado à divulgação. Mantenha binários, resultados de engenharia reversa e dados privados fora do Git; não faça upload de arquivos sem autorização. Análise estática também deve ocorrer em ambiente isolado quando os arquivos forem desconhecidos. Os diretórios inputs/ e runs/ são ignorados pelo Git. Nunca suba segredos. Não execute alvos desconhecidos; o único código executado pelos testes é o exemplo criado neste projeto.

A automação de testes do GitHub é manual para limitar consumo de recursos. Consulte docs/STATUS.md para próximos passos.

## Versão 0.2: validação reproduzível

No Codespaces, após reconstruir o contêiner com JDK 25, execute:

```bash
bash scripts/install-ghidra.sh
bash scripts/verify-ghidra.sh
python -m reverseforge.cli verify-demo --out runs/verification --random-cases 100
```

Ghidra 12.2 foi fixado à versão oficial e ao SHA-256 publicado em https://github.com/NationalSecurityAgency/ghidra/releases/tag/Ghidra_12.2_build. O JDK 25 é requisito dessa versão conforme https://github.com/NationalSecurityAgency/ghidra/tree/master/GhidraDocs. O instalador baixa o arquivo oficial, valida seu hash antes de extrair e não altera a instalação Java do sistema. A instalação anterior é reutilizada sem nova verificação, se presente. O download precisa de conexão de rede e espaço em disco.

O comando de verificação compara apenas dois exemplos C originais já presentes no repositório, com oito casos fixos e entradas pseudoaleatórias reprodutíveis. Relata falhas de compilação e diferenças de resultado; não executa arquivos desconhecidos. O workflow **Ghidra integration smoke test** é manual, para evitar consumo de recursos não solicitado.

**Validação v0.2:** 10 testes Python passaram localmente e no GitHub Actions; a comparação local aprovou 108 casos. O [smoke test real do Ghidra](https://github.com/reverseai001/reverseforge-ai/actions/runs/52121121293) confirmou instalação com SHA-256 e exportação de 19/19 funções do exemplo. O contêiner Codespaces ainda não foi construído e validado. Isso não comprova fidelidade de código reconstruído de programas arbitrários.

## Versão 0.3: colaboração por evidências

A exportação do Ghidra agora inclui o SHA-256 do binário e do arquivo de funções. O comando `prepare` cria um pacote de contexto limitado, um guia de tarefa e um modelo JSON de proposta. `validate-proposal` valida a estrutura e os IDs de evidência sem executar o código proposto.

```bash
python -m reverseforge.cli prepare runs/ghidra-demo --authorized --out runs/packet
python -m reverseforge.cli validate-proposal runs/packet/packet.json runs/proposal.json
```

Reexecute o Ghidra para gerar evidências v0.3 antes de usar esses comandos. Consulte [o fluxo colaborativo](docs/AGENT_WORKFLOW.md). As IAs ainda não são chamadas automaticamente; preparação e validação são locais. Uma proposta aprovada na estrutura não comprova correção ou equivalência.

**Validação v0.3:** [execução real na nuvem](https://github.com/reverseai001/reverseforge-ai/actions/runs/52127002055): 17 testes aprovados, 19 funções exportadas e selecionadas no pacote, proposta de exemplo validada na estrutura e 108 comparações aprovadas. A proposta foi criada com código C original do repositório, não gerada por um modelo.

## Versão 0.4: orquestração inicial

Sessões de trabalho reúnem até três propostas independentes (GPT, Claude e Gemini) vinculadas ao mesmo pacote. O comparador registra as diferenças textuais; não escolhe um vencedor sem testes. Há adaptadores opcionais de APIs oficiais, com autorização explícita, e um verificador de sintaxe C/C++ isolado por Docker. Consulte [o fluxo colaborativo](docs/AGENT_WORKFLOW.md) para comandos e limites.

As respostas dos provedores são testadas com mocks; chamadas reais exigem suas próprias chaves, autorização e eventual cobrança. O fluxo manual não consome APIs. Nenhum programa arbitrário é executado.

**Validação v0.4:** [teste real no GitHub Actions](https://github.com/reverseai001/reverseforge-ai/actions/runs/52129183526) aprovado: 27 testes, 19/19 funções do Ghidra, 108 comparações do exemplo original, três propostas manuais comparadas e sintaxe C verificada via Docker GCC sem diagnósticos. O teste não chamou GPT, Claude ou Gemini e não prova equivalência de propostas arbitrárias. O workflow permanece manual.

## Versão 0.5: projetos independentes

Crie uma pasta/repositório privado por alvo autorizado, com identidade própria, ledger de tarefas, prioridades, dependências, reservas, revisão independente, rodadas limitadas e confirmação humana.
`project-init`, `project-status`, `project-history` e `project-task` funcionam offline. Leia [o guia multiprojetos e prompt reutilizável](docs/PROJECTS.md). O registro local não é serviço de coordenação remota: sincronize e incorpore reservas por PR antes de trabalhar. Não há envio automático nem chamada de IA.

**Validação v0.5:** 39 testes locais e [na nuvem](https://github.com/reverseai001/reverseforge-ai/actions/runs/52132870358), incluindo isolamento, reserva concorrente local, dependências e revisão. Não foram conectadas plataformas externas nem testada colaboração entre clones reais.

## Versão 0.6: ferramentas e modding

[Guia de ferramentas e mods](docs/MODDING_AND_TOOLS.md): seleção por formato e engine declarada, adaptadores javap/ILSpy/WABT, registro de artefatos por hash no ledger, gerador de addon de editor Godot e demonstração de mod data-only num jogo de pontuação original. JADX, radare2, angr e SDKs Unity/Unreal/Fabric são recomendados, não integrados. Nenhum jogo externo é executado.

**Validação v0.6:** 49 testes e [javap real no GitHub Actions](https://github.com/reverseai001/reverseforge-ai/actions/runs/52135441992), usando Java original. Godot não executado e ILSpy/WABT não validados com alvos reais. Workflow manual.

## Versão 0.7: perfis de engines e dependências

[Guia v0.7](docs/ENGINE_PROFILES.md): perfis por indícios de arquivos (Unity Mono/IL2CPP, Godot, Unreal, Fabric), dependências estáticas ELF/PE, adaptador JADX de classe única, pacote fonte Unity original e smoke de ferramentas Java/.NET. Nenhuma identificação por nome é confirmação de engine ou licença de modding.

**Validação v0.7:** 60 testes e [smoke real de JADX e ILSpy](https://github.com/reverseai001/reverseforge-ai/actions/runs/52137342948) com arquivos Java/C# originais, incluindo compilação C# do helper Unity. Unity runtime e APK/DEX reais não testados. Workflow manual.

## Versão 0.8: distribuição de mods

[Guia de lançamentos comuns e Nexus Mods](docs/MOD_RELEASES.md): manifesto de requisitos, compatibilidade, dependências, permissões, créditos e divulgação de IA; ZIP com arquivos explicitamente autorizados; recibo de SHA-256, instruções, changelog e rascunho da página Nexus. Nenhum upload ou instalação automática. Adaptador rabin2 experimental e smoke WABT em fixture original.

**Validação v0.8:** 72 testes, pacote original e recibo verificados, [WABT real na nuvem](https://github.com/reverseai001/reverseforge-ai/actions/runs/52138440424). rabin2 simulado; sem publicação ou instalação de mod real. Workflow manual.

## Versão 0.9: TextureForge

[Guia TextureForge](docs/TEXTUREFORGE.md): seis mapas procedurais originais, inspeção por hash, conversão PNG/TGA/DDS com DXT1/DXT5, mipmaps PNG e pacote Nexus/comum. Extra Pillow para CPU no Codespaces; não usa APIs de imagem. Não testa renderização no jogo.

**Validação v0.9:** 83 testes e [fluxo real TextureForge em nuvem](https://github.com/reverseai001/reverseforge-ai/actions/runs/52139966523): seis mapas originais, DDS DXT1, oito níveis de normal e ZIP Nexus rascunho verificado. Codespaces ainda não reconstruído; workflow manual.

## Versão 1.0: projetos grandes e modding avançado

[Guia de arquivos grandes e mods](docs/LARGE_PROJECTS.md): inventário streaming, lote de upscale 2x com retomada (Lanczos e adaptador Real-ESRGAN externo experimental), ZIPs independentes até 1536 MiB, perfis QoL/prática offline/bugfix/DLSS/Ray Reconstruction/Blackwell e fixture original de prática. Não há integração Nvidia real nem inferência Real-ESRGAN validada.

**Validação v1.0:** 93 testes e [fluxo real na nuvem](https://github.com/reverseai001/reverseforge-ai/actions/runs/52141480130): 192 MiB sintéticos em três ZIPs, retomada do lote Lanczos 2x. Real-ESRGAN simulado, NVIDIA planejamento. Workflow manual.

## Versão 1.1: grafo de funções e BugForge

[Guia de referências cruzadas e regressões](docs/BUGFORGE_AND_GRAPHS.md): exportação de XREFs estáticos do Ghidra, grafo JSON/DOT com hash verificado, evidências para agentes e comparação de relatórios de regressão com feedback. Fixture C original demonstra bug antes e após correção. Sem execução arbitrária nem reparo automático.

**Validação v1.1:** 103 testes e [Ghidra real na nuvem](https://github.com/reverseai001/reverseforge-ai/actions/runs/52142862906), chamada main → transform e referências a dados confirmadas, bug original corrigido (5/5 casos após, 0 regressões). Workflow manual.

### v1.2: symbolic models and real neural texture runner

See [advanced analysis and x2 model](docs/ADVANCED_ANALYSIS.md) for the bounded Z3 comparator, explicit model semantics, pinned Real-ESRGAN x2plus inference and usage. Run the advanced smoke manually on original fixtures; no automatic paid services or user binary execution.

### v1.3: ELF structure and flow evidence

See [binary evidence](docs/BINARY_EVIDENCE.md) for DWARF structure metadata, optional angr static CFG, and bounded symbolic emulation of an original pure-function fixture. No arbitrary binary execution.

### v1.4: ModScout reuse-first research

See [ModScout](docs/MOD_SCOUT.md) for eight platform search plans, opt-in metadata adapters, candidate compatibility/permissions review and local archive intake. Existing compatible mods can reduce duplicated work, but source reuse requires permission and runtime testing.

### v1.5 — Candidate validation and review
After importing an authorized C or C++ proposal into a private session, see [Validation](docs/VALIDATION.md) for a network-disabled, opt-in compile/link check with a trusted local Docker image, importing independent test observations, and handing a failed candidate back to GPT/Claude/Gemini in a new revision session. No unknown executable is run. ModScout resolves recent Nexus ID-only records with up to five individual metadata requests.

### v1.6 — SDK and structure-layout review
See [SDK and layout review](docs/SDK_LAYOUT_REVIEW.md) for evidence-based DWARF layout comparison, original Unreal source-plugin scaffold and disposable installation/uninstallation review for Unity, Unreal and Godot scaffolds. No game/editor runtime is implied.

### v1.7 — Mod stack planning
See [Mod stack planning](docs/MOD_STACK.md) for bounded exact-version dependency and file conflict resolution, explicit overrides, verified release inventory import and disposable installation/restoration evidence. No real game modification or automatic download.

### v1.8 — Fabric metadata adapter
See [Fabric metadata](docs/FABRIC_METADATA.md) for turning the dependency ranges declared in authorized local Fabric JARs into the exact-version catalog used by mod stack planning. Bundled JARs and aliases are reported, not resolved. No mod or loader is run.

### v1.9 — Layout evidence, loader catalog and two-agent flow
[Layout evidence](docs/LAYOUT_EVIDENCE.md) puts observed structure layouts in agent packets, checks proposed headers at compile time, compares proposals by tokens and function, and records tool versions. [Loader catalog](docs/LOADER_CATALOG.md) resolves Fabric aliases and bundled JARs and reads Quilt, Forge, NeoForge and Thunderstore metadata. The main flow is now ChatGPT and Claude, with a [shared roadmap](docs/ROADMAP.md). No mod, loader or game is run.

### v2.0 — SKSE, UE4SS and Forge bundles
[SKSE and UE4SS](docs/SKSE_UE4SS.md) reads the compatibility an SKSE64 plugin declares and reviews which UE4SS mods a folder would start. The [loader catalog](docs/LOADER_CATALOG.md) now reads JARs bundled by Forge and NeoForge. No DLL, mod or game is run.

### v2.1 — C++ classes, Ghidra types and isolated behavior comparison
[Type layouts](docs/TYPE_LAYOUTS.md) reads classes, base classes, unions and nested members from debug information, drafts a checked C++ header and accepts Ghidra's types as inferred evidence. [Behavior comparison](docs/BEHAVIOR_COMPARISON.md) runs two reviewed proposals on the same inputs in locked-down containers, only when you opt in. New UE4SS Lua and SKSE64 starters. The analyzed program is never run.

### v2.2 — PDB files, templates, imported results and BepInEx
[PDB files and templates](docs/PDB_AND_TEMPLATES.md) reads classes, functions and data names from the PDB of a Windows program, writes template instances in draft headers and infers a template from its instances. [Behavior comparison](docs/BEHAVIOR_COMPARISON.md) can use results that you recorded from the original program in a separate VM. [BepInEx](docs/BEPINEX.md) reviews which plugins a folder would load, and there is a new starter. `ue4ss-review` accepts extra Mods folders. The analyzed program is never run.

### v2.3 — BepInEx 6
`bepinex-review` now decides which BepInEx 6 plugins would load, including version ranges. Checked against the real BepInEx 6 chainloader. See [BepInEx](docs/BEPINEX.md).

### v2.4 — Android: from an authorized APK to an original app
[Android](docs/ANDROID.md) reads an APK, records evidence for selected classes, checks a written specification, generates an independent Kotlin app, builds it and verifies the result. The analyzed APK is never installed or run. The whole path was tested with two original apps, without a device or emulator.

### v2.5 — Knowledge index and context packs
[Knowledge](docs/KNOWLEDGE.md) keeps exported evidence in a private index for each project, so an agent can search first and read only the functions a question needs. Context packs are normal evidence packets with a size limit, built from checked run files and reused when the same question comes again.

### v2.6 — Desktop flow and private artifacts
[Desktop](docs/DESKTOP.md) covers the way from an authorized Windows or Linux program to an independent new one: which adapter fits, evidence, a written specification, held-out cases and an automatic comparison. [Artifacts](docs/ARTIFACTS.md) records large private files and copies them to a private folder, with resume and checks. Context packs now also find callers, strings in tables and functions that are only used through their address.

### v2.7 — Jobs and workers for cloud and local use
[Jobs](docs/JOBS.md) let a worker on Linux or Windows, in the cloud or on your own computer, do known work on recorded files: leases, checkpoints, cancel, retry, limits and checked results. Private projects now work on Windows. [Hybrid plan](docs/HYBRID_PLAN.md) describes what comes next: GPU textures, ReverseForge Studio and MCP. See the sections below for their state.

### v2.8 — Google Drive, credentials and cache
[Google Drive](docs/DRIVE.md) can be the private store of a project: one selected folder, the narrow scope `drive.file`, resumable uploads and downloads, checked hashes and a local cache with a size limit. Credentials stay in the store of the operating system. Tested against a local stand-in; the first use with a real account needs the owner. [Passo a passo em português](docs/CONFIGURACAO.md).

[Workers on several computers](docs/WORKERS.md): one setup script for Windows, Linux and containers, and a job queue in the connected Google Drive that cloud and local workers share without opening a port. Tested against a local stand-in for Google; nothing was created on Google Cloud.

### v2.9 — Textures with AI on the GPU or CPU
[Enlarging textures](docs/TEXTURE_UPSCALE.md) 2 or 4 times with the models you choose for colors (UltraSharp V2, PBRify V4, PBRify SPAN V4, RealisticRescaler and others), and exact rules for normal maps, masks and alpha: tiles that fit the free GPU memory, recovery after memory errors and jobs that continue after an interruption. PBRify V4 and SPAN V4 ran on the owner's RTX 5070; no game has shown a result yet.

[DDS](docs/DDS.md): BC1 to BC5 and BC7 with embedded mipmaps, made with the right rule for colors, holes, normal maps and data, and checked after writing.

[Frame times](docs/FRAME_METRICS.md): read PresentMon captures and compare repeated runs before and after a change.

### v3.0 — ReverseForge Studio
[ReverseForge Studio](docs/STUDIO.md): a dark interface in Brazilian Portuguese for projects, the job queue, workers, live hardware, and textures with a comparison of original and result. A small Tauri window over the same engine, with an installer for Windows. In review.

**Oficina de mods (4.0) e tokens (4.1):** *Mods & jogos* leva de arquivos e um objetivo até uma tarefa real, com pesquisa, recomendação e plano aprovado. O chat mostra para onde vão os tokens e deixa limitar o contexto. O que já foi testado de verdade está em [FUNCIONALIDADES.md](docs/FUNCIONALIDADES.md) e [TOKENS.md](docs/TOKENS.md).

[Questions from agents](docs/MCP.md): an MCP server over the knowledge index of projects the owner allowed. Queueing known job types needs a separate permission.

**Jogos instalados (4.2):** o Studio acha jogos da Steam, Epic, GOG e Xbox, ou uma pasta que você escolhe, sem copiar o jogo. Mostra a versão com a fonte, indexa os arquivos no computador e pergunta antes de um agente receber qualquer um deles.

**Diagnóstico (4.3):** a página *Diagnóstico* mostra o que cada parte fez e o que falhou, e gera um ZIP para pedir ajuda, que você confere antes. Tudo fica no computador. Se o motor não abrir, `reverseforge-studio --diagnostics PASTA` gera o pacote sozinho.

**Desenvolvimento (4.4):** em *Equipe de IA*, *Abrir painel* mostra as etapas de um trabalho, os checkpoints, as mudanças nos arquivos, os testes e o uso. O trabalho fica no projeto: dá para pausar, voltar a um checkpoint e passar para outro agente, mesmo depois de uma falha.

**Do pedido ao mod (4.5):** escreva o que quer com as suas palavras. O Studio escolhe as ferramentas e diz o motivo, lê classes e textos dos programas, pesquisa o que já existe (se você quiser), compila mods em C# contra as DLLs do seu jogo e faz os passos aprovados em ordem. Os agentes usam a mesma pesquisa e o mesmo índice.

**Seus arquivos:** cada projeto fica só no seu computador até você escolher outra coisa, e nada é apagado sozinho. Veja [STORAGE.md](docs/STORAGE.md).

[ModScout](docs/MOD_SCOUT.md) now also searches Thunderstore and lists which game versions the releases of a mod declare.
