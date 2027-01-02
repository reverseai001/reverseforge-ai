# Continuidade entre sessões e contas

Leia primeiro a [visão](VISION.md). Esta página diz onde o trabalho parou. Atualize e envie ao GitHub em cada etapa importante; uma sessão pode acabar sem aviso.

## Agora: checkpoint da issue #78 (01/01/2027)
**Referência permanente do dono:** [issue #78](https://github.com/reverseai001/reverseforge-ai/issues/78). Os requisitos dela são tarefas do [roadmap](ROADMAP.md), cada uma com “Accepted when”. Comece por ela, por esta seção e pelo código.

- **Branch:** `claude/advanced-engine-a`, criada da `main` em `acb8e46`.
- **Autorizado pelo dono:** seguir sozinho dentro da issue #78; atualizar o checklist dela; a **Etapa C** (FFX/X-2 HD, Unreal 4 e 5, REDengine), depois da otimização, da avaliação dos provedores e da consolidação inicial da memória. **Não autorizado:** merge na `main`, releases, gasto, mais recursos na VM, contornar DRM ou criptografia, publicar arquivo ou código de jogo.
- **Checkpoint GPT de texturas (01/01/2027):** dono e ZIP conferido: 4/4 CUDA PBRify DAT/SPAN em 2x/4x; 6 DDS BC3 validados, 6 hashes de origem iguais, scan amplo 6/6 e prévia 3D 2x aberta em Windows. Benchmark representativo e escolhas do dono concluídos. Consulte [TESTES_REAIS, 6p](TESTES_REAIS.md#checkpoint-6p--01012027-rtx-5070-modelos-preferidos-e-classificação) antes de repetir medições ou downloads. Próximo para texturas: `texture-semantic-groups` e `texture-profile-local` (papéis escalares, mapas irmãos, política dos quatro modelos, 2x/4x); as duas correções foram feitas em seguida (`7ce1f33` a `28a9b1f`) e o lote está liberado. A validação completa no Studio/jogo continua aberta. Este checkpoint não autoriza merge na main ou release.
- **Concluído (escrito e medido; “review” no roadmap até o dono conferir):**
  - Mapa rápido, vários leitores, validação cruzada (`781531e` a `5c8e19a`; BENCHMARK 13 a 15).
  - Ghidra em programas grandes: começa com o que o mapa já sabe, sem desligar analisador nenhum; projeto guardado; memória entre projetos; versões (`4e0acba`; BENCHMARK 16 e 17). CPython: 464 s para 128 s. SQLite: 182 s para 84 s. Funções 100% nos dois. Nenhum dos 14 programas pequenos nem dos 14 do Visual C++ ficou pior (BENCHMARK 16 e 18).
  - Pacotes de jogos, só listar e tirar: VBF, PAK, UTOC e RDAR (`447880e`), BSA e BA2 (`creation.py`, `lz4.py`), Unreal 5.8 e 6.0, e o que cada arquivo é (`assets.py`, `pack-assets`). Conferidos com 123 amostras de terceiros: [PACOTES.md](PACOTES.md), BENCHMARK 19, `benchmarks/samples.json`. **Não procure amostras de novo:** `python scripts/samples.py get PASTA` baixa todas e confere os hashes.
  - Pesquisa dos provedores ([PESQUISA_MOTORES.md](PESQUISA_MOTORES.md)), memória ([MEMORIA.md](MEMORIA.md)) e o que ela poupa a um agente ([TOKENS.md](TOKENS.md), `1a0dc6b`).
  - **Modificação** (pedido do dono de 31/12/2026, abaixo): `repack.py` (grava BSA, BA2 e VBF, e cria PAK), `studies.py` (memória dos pacotes), `rework.py` (plano, troca, recibo), comandos `pack-study`, `pack-plan`, `pack-edit` e `pack-check`; `scripts/pilot-openmw.py`, `bench-memory.py` e `local-games.py`. [MODIFICACAO.md](MODIFICACAO.md), BENCHMARK 20.
- **Pedido do dono de 31/12/2026, vale até o fim da fase:** o motor passa de leitura e análise para **modificação funcional**. Em ordem: um fluxo completo antes de muitos formatos; memória consultada antes de cada análise; provedores só com ganho provado; gráficos com prioridade para UE4/5, Unity, Creation, REDengine e Final Fantasy (UE1 a 3 não); preparar o teste local e não esperar por ele; não declarar suporte completo quando só há leitura. Continua sem merge, release, gasto nem arquivo de jogo no repositório.
- **Em desenvolvimento:** `continuity-78`. `ghidra-selective` e `msvc-benchmark` estão medidos e em “review”.
- **Pacote de passagem** (`hybrid-handoff`): escrito, `handover.py`; falta a tela e uma etapa real.
- **Memória entre computadores** (`memory-share`): os comandos existem e têm teste. `tech-knowledge`: as fichas na memória do motor (`memory-look`); cada adaptador novo traz a sua.
- **Diretrizes de modernização gráfica (31/12/2026):** o texto do dono, na íntegra, está em [DIRETRIZES.md](DIRETRIZES.md) e na issue #78 (seção 8). Viraram as tarefas `model-nif`, `model-formats`, `model-animation`, `texture-purpose`, `upscale-choice`, `shader-coverage`, `memory-similar` e `graphics-flow`. Nada do que estava pendente antes saiu da lista.
- **Diretrizes gráficas, onde está:** modelos (`nif.py`, `gltf.py`; o piloto roda no GitHub com `-f only=models`; falta um motor ou o jogo mostrar um), uso das texturas (`purpose.py`, `texture_habits.json`; `scripts/bench-purpose.py`) e índice dos shaders (`shaders.py`, `pack-shaders`; a causa dos “5 de 1.080” era o Oodle, e 1.080 eram peças). Medidas: BENCHMARK 21 a 23.
- **Oodle, defeitos e o fluxo por pedido:** `oodle.py` usa o `ooz` se o dono o instalar (PACOTES.md); `defects.py` aponta defeitos; `graphics.py` vai do pedido ao pacote conferido em 13 passos (`graphics-plan`, `graphics-run`, `graphics-show`, tarefa `package-graphics`). Medidas: BENCHMARK 24 a 26. O SwinIR foi medido e não entra.
- **Memória entre projetos** (`memory-similar`): nomes, irmãos e pacotes ensinam (BENCHMARK 22); provado com mods de sete autores (`bench-purpose.py authors`): um nome sem final é um hábito da engine (`purpose._bare`), e só conta com quatro fontes de acordo. Não medido: pastas e estrutura dos recursos. Está em “review”. Suíte de 31/12/2026: 147 módulos, 2.051 testes.
- **Modelos do Skyrim de 2011:** prontos e conferidos com o Blender e o Nifly (`069994c`, `2d2bc11`).
- **Unity:** `unity.py` faz de um pacote da Unity mais uma classe de `inside.PACKS`, com o UnityPy 1.25.0 opcional. Os testes que precisam dele e o piloto rodam no GitHub (`-f only=unity`). BENCHMARK 27 e 28. `unity_mesh.py` leva as malhas a GLB e de volta, e `unity_move.py` as animações (lugar, giro e tamanho); `unity_legacy.py` cuida da forma antiga (só com arquivos nossos) e `unity_human.py` das figuras humanas (músculos; uma figura pública, com o arquivo do autor). O AssetStudio só serve de comparação nos momentos das chaves, e não para giros em graus: ele usa outra ordem. Malhas com ossos saem com o esqueleto, e pesos e vértices novos voltam (28 malhas públicas, também da Unity 6). O AssetStudio vê os mesmos pesos em 9 de 9. Malhas compactadas (`unity_packed.py`) são lidas e, mudadas, voltam na forma comum. Falta: a própria Unity abrir um pacote.
- **Unreal:** `unreal_models.py` tira modelos em GLB com duas partes opcionais: `tools/unreal-models` (C#, usa o CUE4Parse) e o `marauder`, que lê os nomes das propriedades no executável parado. O piloto roda no GitHub (`-f only=unreal`, com Windows). BENCHMARK 29. O modelo mudado volta com os mesmos vértices em um contêiner pequeno (`uemesh.py`, `uesmall.py`; BENCHMARK 30). Falta: um motor da Unreal abrir um, um jogo comercial, e texturas de outro tamanho em PAK da 5.x (em UTOC estão prontas: `uetex._first` da 5.0 à 5.2, `_loaded` da 5.3 em diante). **Modelos reais com ossos** (5.0): lidos e postos de volta com a lista de propriedades de outro jogo, ajustada (`uenames.LATER`, `unreal_models._borrowed`; BENCHMARK 36). **Pesos** (`ueskin.py`) **e movimentos** (`ueanim.py`; ACL em `acl.py`) são lidos no recurso, conferidos com o CUE4Parse e gravados (BENCHMARK 37), também em jogos públicos da 5.4, 5.5 e 5.8 (`-f only=unreal-acl`; lista de outros jogos prontos na seção 37). O `.glb` de outro leitor só leva quatro ossos por vértice: o resto não é mudança. O estudo curto roda com `-f only=unreal-study`. **Unreal 4:** dois jogos públicos entraram nas amostras (4.7 e 4.2x); texturas lidas (`uetex._older`), classes pelo cabeçalho antigo (`assets.old`), texturas de outro tamanho (`uetex.resize`) em um PAK pequeno, também por um pedido (`graphics`) e na tela. BENCHMARK 35.
- **Peças com ossos** (`nifskin.py`): vértices novos e pesos pintados voltam, no Skyrim (partes do corpo) e no Fallout 4 (segmentos). O Blender ignora o tamanho de um osso em repouso; `_bound` o passa para a matriz da pele, menos em modelos com movimentos. Falta um modelo público com duas partes do corpo e um com segmentos divididos.
- **Movimentos** (`model-animation`): `nifmove.py` (dentro dos `.nif`) e `hkx.py` (personagens do Skyrim e, com só três amostras públicas, do Fallout 4; sem o kit da Havok). BENCHMARK 31 e 32. O piloto roda no mesmo `-f only=models`. `kf.py` faz o mesmo com os `.kf` do Fallout 3 e do New Vegas (`-f only=kf`, com o PyFFI como testemunha). `acl.py` lê e grava a compactação ACL da Unreal (`-f only=acl`, com a própria ACL; `-f only=unreal-acl`, em jogos públicos). Falta: mais amostras do Fallout 4 com muitos ossos, um clipe antigo (*Legacy*) público que mova algo, uma segunda figura humana da Unity, e um jogo mostrar um. Cores e visibilidade que mudam com o tempo ficam como estão: um editor não as recebe por um `.glb`. Repositórios que publicam o código da Havok ficam de fora: não leia nem use.
- **Arquivos da pessoa no fluxo gráfico: pronto** (`graphics.plan(put=)`, `graphics-plan --put`, `put` em `package-graphics`, e a tela): modelo, movimento e imagem mudados em um editor vão para o mesmo pacote novo. Em um PAK da Unreal 4 e em um UTOC da Unreal 5 o fluxo só amplia texturas; arquivos da pessoa vão com `pack-edit --only-changed`. Na fila, para os agentes e no Studio, o `.utoc` vai com o `.ucas` dele (`worker._boxes`, `_laid`).
- **Tela do fluxo gráfico: pronta** (`studio/ui/gamepack.js`; Texturas IA, **Pacote de jogo**), sobre as mesmas tarefas `package-graphics`; toda frase nova de `graphics.py` precisa de tradução em `PACK_SAYS`, e o teste da janela cobra as de `UNABLE`. Pacotes da Unity (`.bundle`, `.unity3d`, `.assetbundle`) também entram como tarefa; o computador precisa do UnityPy, e o motor diz isso quando falta.
- **REDengine 4:** `redarchive.py`, `cr2w.py`, `redtex.py` e `redmesh.py` leem, mudam e gravam pacotes, recursos (também em JSON), texturas e modelos, sem programa de outros. O WolvenKit confere no GitHub (`-f only=red`, Linux e Windows). BENCHMARK 33. A primeira linha de uma textura é a de baixo. Movimentos (`.anims`): `redmove.py`, conferido com `-f only=redmove` (o WolvenKit precisa de uma pasta de jogo de mentira com o `.rig`, e recebe um arquivo por vez). Ossos e pesos dos modelos: `redmesh.py` e `nifskin.painted`, conferidos por `scripts/pilot-redmesh.py` no mesmo trabalho (`-f only=redmove`). Falta: um corpo de personagem público, `animAnimationBufferSimd` (sem amostra pública legítima), e o jogo.
- **PhyreEngine** (`phyre.py`, `phyre_mesh.py`): texturas, modelos, esqueletos, materiais e movimentos de FFX/X-2 HD e FFXII saem e voltam, também com outra geometria e outras chaves. Só com arquivos nossos; o smbedit (MIT) concorda em 1.404 conferências (`-f only=phyre`, BENCHMARK 34). Ossos, pesos e movimentos: o ed8pkg2glb (MIT) concorda em 115.794. O dono o autorizou **só em `c076d638`, só para essa conferência**; roda com `scripts/pilot-phyre-bones.py`, isolado por `scripts/apart.py`. Falta ler o FFXII do dono (TESTES_REAIS 6n). Não use o repositório com o PhyreEngine vazado. **FF16Tools:** o AGENTS.md dele proíbe o uso por IA, mesmo só ler; não abra. Dos 107 repositórios da nossa lista, nenhum outro com AGENTS.md proíbe o uso.
- **Especialista guiado** (`guided-specialist`): `specialist.py`, comandos `specialist-start`, `-go`, `-tell` e `-show`. Junta o que já existia (survey, memória, `graphics`, `rework`) em um caso gravado em arquivo, com um passo por vez; no Skyrim entrega arquivos soltos, na Unreal um pacote pequeno. Pelo MCP, `state` com o pedido diz o caminho no jogo vinculado (`in_the_game`). Medido em três jogos públicos da Unreal (`scripts/pilot-specialist.py`, no trabalho `unreal`; BENCHMARK 35). Um caso inteiro também anda só pelas ferramentas do MCP (`test_an_agent_leads_a_whole_case_by_its_tools_alone`), e `jobs` diz ao agente o que saiu (`outcome`); nenhum modelo de IA participou desse teste. Falta: tela, o roteiro completo de texturas da visão (item 13) e um jogo real (TESTES_REAIS 6o).
- **Texturas com IA (pedido de 01/01/2027, no fim de [DIRETRIZES.md](DIRETRIZES.md)):** `texture_models.json` lista 22 modelos com autor, licença e hash; `looks.py` mede fidelidade e semelhança em separado; `texture_advice.py` recomenda por material, forma gravada, objetivo e escala, com o grau de certeza; os números que ele usa vêm em `texture_results.json`, feito por `scripts/bench-texture-ai.py package`. O benchmark roda no GitHub com `-f only=texture-ai` (cerca de uma hora, 40 partes); se um download falhar, `gh run rerun --failed`. BENCHMARK 38 e 39; uso em [TEXTURE_UPSCALE.md](TEXTURE_UPSCALE.md). Mapas feitos só da cor foram medidos e não entram em plano nenhum. A placa e o gosto do dono estão no checkpoint 6p de TESTES_REAIS: não repita esses testes.
- **Texturas por categoria e mods separados (pedido J, 01/01/2027, `6f02a10` e `0c6dcd6` em diante):** pesquisa em [PESQUISA_TEXTURAS.md](PESQUISA_TEXTURAS.md) (não repita), uso em [TEXTURE_PACKS.md](TEXTURE_PACKS.md). `texture_kinds.py` responde objeto, mapa e material; `texture_packs/*.json` são os pacotes por jogo; `texture_eye.py` é o olhar opcional (BENCHMARK 40); `texture_users.py` pergunta aos modelos que usam a textura (BENCHMARK 41); `texture_same.py` acha a mesma imagem em outro tamanho (BENCHMARK 42); regras em `texture_sets.py`; agentes sugerem por `textures` no MCP; `modpacks.py` faz e confere os ZIPs. Falta: um jogo abrir um (6r), as telas no Studio e pacotes de mais jogos. As avaliações do dono no laboratório do FFXII não estão no repositório: só a preferência dele foi registrada.
- **Texturas em três dimensões e perfis (pedido K, 01/01/2027, `7ce1f33` a `be3ce8d`):** o texto está no fim de [DIRETRIZES.md](DIRETRIZES.md). `texture_names.part` e `groups` leem o fim do nome e juntam os mapas; `texture_profiles.py` guarda a ordem de modelos e as regras da pessoa (`texture-profiles.json`, ao lado da memória), e o plano da pasta leva uma cópia; `texture_sets.steps` decide, com os motivos `no_ai`, `no_model` e `map_kept`; `upscale.bring` traz um modelo do disco; `dds.as_before` copia cabeçalho, sRGB e mipmaps. `backend: "lanczos"` é só o nome antigo de “sem modelo”; `way_of` diz o método de verdade. **Próximo passo do dono:** TESTES_REAIS 6s, um comando. Falta: as notas do laboratório dele (peça o arquivo), telas de regras no Studio, um jogo.
- **FFXII, arquivos abertos** (`e1518f4`): `pack-edit --only-changed` em um `.vbf` grava só os arquivos mudados, em uma pasta para um carregador de arquivos, e `rework.lay` os coloca. O VBF inteiro refeito continua possível. Nenhum dos dois foi aberto pelo jogo. O dono já confirmou, no jogo, uma textura trocada por fora; o resto do que ele viu está em TESTES_REAIS como evidência parcial. Próximo passo dele: `pack-odd` (6n) e 6q. A pasta do carregador é `mods\deploy\ff12data`, dita por três fontes públicas; nós não vimos o jogo abrir um arquivo ali.
- **REDengine, árvore de ossos** (`76024e6`): com o `.rig`, o modelo sai com o esqueleto em árvore; 52 de 52 modelos voltaram byte a byte.
- **Próxima tarefa:** o que falta em `model-animation` e `model-formats`. Em “review”, à espera do dono ou de um jogo: `shader-coverage`, `shader-provider`, `upscale-choice` e `graphics-flow`. Pronto e em “review”: `pack-carry`, que leva um mod para a versão nova do pacote (`package-carry`). Prontos e em “review”: o PAK pequeno (`package-writer-unreal`, `14aa7d5`) e as tarefas `package-study` e `package-change` (`package-jobs`), e `pack-check --witness` (`package-witness`). A textura da Unreal também está pronta e em “review” (`uetex.py`, `unreal-texture`): sai em PNG ou DDS e volta em um PAK pequeno. **Também aberta:** a tela da memória e do pacote de passagem no Studio (o visual não muda). Depois: `guided-specialist`; programas maiores do Visual C++ e com `/GL`. **Não iniciado:** o resto, na ordem do roadmap.
- **Resolvido:** a pasta temporária de uma análise morta à força sai na análise seguinte (`scratch.py`). As que são de antes disso ficam, porque não têm a marca.
- **O dono, em 31/12/2026:** está longe do computador e tem instalados só o FFXII The Zodiac Age e o Skyrim. Quer a família do Skyrim e do Fallout 4 atendida. O desenvolvimento não espera pelos arquivos dele. Amostras: só as publicadas com licença; nada pirateado, vazado ou de origem duvidosa, e nenhum serviço pago.
- **O “port de GTA 6” não entra em nenhum teste:** a origem é desconhecida.
- **Só o dono pode:** a etapa 6n de [TESTES_REAIS.md](TESTES_REAIS.md), agora um comando só, para o Skyrim e o FFXII. Nenhum VBF público feito por outros foi achado.
- **Amostras deixadas de fora:** repositórios sem licença, arquivos do Fortnite, `ffx-rust` (refeito a partir do jogo) e `OStrap` (conteúdo adulto). As chaves de jogos que aparecem no código do CUE4Parse não foram usadas nem copiadas.
- **Decisões, com medida:** Capstone como biblioteca; Ghidra é a análise profunda; o Rizin é candidato em ARM de 32 bits; o rz-ghidra não é uma segunda testemunha, porque usa o descompilador do Ghidra; REA, BSim e BinDiff preservados; `knowledge-pack` não vai ao MCP. O Ghidra precisa saber primeiro quais funções nunca voltam e receber os desvios da PLT como funções; sem isso, dar a ele os inícios deixou o SQLite mais lento (347 s). Função que passa de 15 s tem uma segunda tentativa de 60 s. Em programas do Visual C++ o Ghidra recebe também o lugar das tabelas de `switch`, e um salto por cima de outra função conta como última chamada.
- **Experimentos que não deram certo:** a lista fica em [EXPERIMENTOS.md](EXPERIMENTOS.md). Leia antes de repetir um.
- **Retomar:** `~/ReverseForge/venv/bin/python scripts/run-tests.py` (5 min); `PART=0/3 node studio/tests/ui.test.js` em três partes; Ghidra 12.2 em `~/ReverseForge/tools`, com `GHIDRA_HOME` e o JDK 25 no `PATH`; no GitHub, `gh workflow run tests.yml --ref claude/advanced-engine-a -f only=windows` (também `test` e `studio`; só pelo nome: `openmw`, `models`, `shaders`, `methods`, `stored`, `unity`, `unreal`, `unreal-windows`, `red`, `redmove`, `phyre` e `texture-ai`) e `ghidra-smoke.yml`.
- **Atenção:** `providers.py` é dos provedores de IA; os leitores de programas estão em `readers.py`. O limite de 3.000 funções (`readers.SMALL`) foi escolhido entre medidas de 700 e 11.423.
- **Não ajuste o mapa ao lz4 nem ao pugixml:** eles são a prova independente.
- **Na VM:** o Capstone 5.0.9 foi instalado em `~/ReverseForge/venv`. Rizin, compiladores cruzados e as compilações do benchmark estavam em uma pasta temporária e somem com ela; tudo se refaz com BENCHMARK.md.

## Issue #76: P1, P2 e P3 escritas, à espera do teste do dono
- **Pedido do dono:** a [issue #76](https://github.com/reverseai001/reverseforge-ai/issues/76), com 29 achados do teste da 5.2.0. O dono pausou depois da P1 e, no mesmo dia, mandou continuar. **Nada de merge, PR nem versão publicada sem autorização.** O número da versão continua 5.2.0.
- **Já está na `main`** pelo PR #77. Branch de origem: `claude/qa-520-p3`, que contém `claude/qa-520-p2`, que contém `claude/qa-520-p1`. Não mude a da P1 (`7987f9d`): o dono valida o instalador dela.
- **Estado:** os 29 itens estão escritos e testados com arquivos próprios. Causa, mudança e provas: últimas três seções de [STATUS.md](STATUS.md) e os comentários da issue. Nenhuma caixa da issue foi marcada: isso só depois do teste do dono no Windows.
- **Instalador com tudo:** [execução 52901352105](https://github.com/reverseai001/reverseforge-ai/actions/runs/52901352105), artefato `studio-installer-windows`, commit `26a81c9`, até 07/01/2027, SHA-256 `c6f229a6f60e68f597a928e821165d89fa87cf082bec906b28e6b3cc2ffc8c89`. Janela, visual e instalador aprovados no Linux e no Windows. Depois dele só mudaram um teste e os documentos.
- **Instalador só da P1:** [execução 52882749302](https://github.com/reverseai001/reverseforge-ai/actions/runs/52882749302), até 07/01/2027, SHA-256 `a8d9fc09d4fcf6c9e102ede278e6946aadac4519792752db85b46ad626fa7cb9`. Ele tem um defeito que só a P3 corrige: o plano pode ficar em “Na fila” depois de um cancelamento, se a lista da fila chegar atrasada.
- **Próximo passo:** o teste do dono, [TESTES_REAIS.md](TESTES_REAIS.md), etapas 6k e 6l. Se ele trouxer problemas, corrija-os primeiro.
- **Na VM:** rode os testes com `~/ReverseForge/venv/bin/python`; o Python do sistema não tem Pillow e dá falhas falsas. O navegador dos testes não está instalado: uma pasta temporária com Node 22, Playwright 1.56.1 e o Chromium dele basta, e ela some quando a VM reinicia.

## Situação da 5.2.0 (30/12/2026)
- **Versão atual:** 5.2.0, integrada à `main` em 30/12/2026 com autorização do dono, antes do teste dele, commit `48479743e1ea857e6808d23249c052ebb828280a`, [execução 52676788045](https://github.com/reverseai001/reverseforge-ai/actions/runs/52676788045), artefato `studio-installer-windows`, até 06/01/2027. SHA-256 `911d06e66c386b5b582050d9f79fa3fe219ac32beb70f50098aeee3fe78f16d2`. Tudo o que o dono pediu em 29/12/2026 está escrito; falta o teste dele, na ordem de [TESTES_REAIS.md](TESTES_REAIS.md). **Publicação:** autorizada; a sessão não tem permissão para criar versões no GitHub, então o dono conclui na página de releases, com a etiqueta `v5.2.0` e o texto de [releases/5.2.0.md](releases/5.2.0.md).
- **Versão anterior:** 5.1.0. O plano de 29/12/2026 está todo escrito. O dono aprovou o visual das telas novas da 4.8 à 5.1 em 29/12/2026 (referências de android, reverse, accounts e workers trocadas). **Nova prioridade do dono, 29/12/2026: aprofundar o motor**, não a janela. O estado está em **Retome aqui**, logo abaixo.
- **Branch mais nova:** `claude/charming-hawking-w5z1mv`, que parte do topo de `claude/gifted-ramanujan-o4r396` (`4415ce5`). Esta contém `claude/v460-integrations` inteira. A anterior foi criada a partir de `claude/v450-tools-and-research`. A 4.6.0 termina no commit `58a3dba`, a 4.7.0 no `480ddf9`, a 4.8.0 no `deb95f4`, a 4.9.0 no `2282cae`, a 5.0.0 no `f4a9039`, a 5.1.0 no `97af48b`; tudo na mesma branch, porque o dono só autorizou o envio para ela.
- **Pedidos do dono:** issues #63 a #69 (4.6) e #71 a #74 (novas), abertas até ele testar. Cada uma tem comentários com o que foi feito e como foi testado.
- **Testes do dono na 5.1.0, no Windows:** [QA_STUDIO_5_1.md](QA_STUDIO_5_1.md), escrito pelo ChatGPT com o dono e publicado primeiro na branch `qa/studio-5.1.0-2026-12-29` (`d797ba5`). Comece pela seção 6: a 6.3 tem os pedidos novos RF-43 a RF-61, a 6.20 a diretriz de uso simples para leigos, e a 6.42 o ponto onde os testes pararam. **Confrontado com o código em 29/12/2026:** [QA_CONFRONTO_5_1.md](QA_CONFRONTO_5_1.md) diz, item por item, o que já existe, o que falta, a prova e a ordem de trabalho.
- **Instalador da versão anterior:** 5.1.0, [execução 52539638456](https://github.com/reverseai001/reverseforge-ai/actions/runs/52539638456), commit `97af48be867b0ac9abd2e41731c8f9941e32e405`, artefato `studio-installer-windows`, até 05/01/2027. SHA-256 `e518588b1d5218f7b0ef480f0c4e3a97bbc4094ff4d6785da041689f9acd05fd`.
- **`main` está na 5.2.0**, com tudo desta branch, inclusive o ciclo do motor. Trabalho novo começa em uma branch a partir dela; nada volta à `main` sem autorização do dono.

## Retome aqui: o que os testes do dono mostraram (tudo escrito, aguarda o dono)
Pedido do dono de 29/12/2026: fechar a lista do motor (mais abaixo) e corrigir os achados da 5.1.0, na ordem de [QA_CONFRONTO_5_1.md](QA_CONFRONTO_5_1.md). Branch `claude/charming-hawking-w5z1mv`, integrada à `main` em 30/12/2026.

| Ordem | Achado | Estado | Prova |
| --- | --- | --- | --- |
| 1 | RF-48, velocidade e tempo do Google Drive | Pronto (`58a5f14`), aguarda o dono | `tests/test_v640.py`, com um Drive simulado |
| 2 | RF-27 e issue #69, tokens em perguntas simples | Pronto (`4848baa`), aguarda o dono | `tests/test_v641.py` e um teste da janela; nenhum modelo real foi chamado |
| 3 | RF-62 e RF-42, análises misturadas e resumo falso do pacote | Pronto (`ce942cc`), aguarda o dono | `tests/test_v642.py`, `tests/test_v468.py` |
| 4 | 6.40 e 6.41, Mod Organizer 2 | Pronto (`226b466`), aguarda o dono | `tests/test_v467.py` e um teste da janela, com pastas escritas para o teste; nenhum gerenciador real |
| 5 | 6.35 a 6.39, plano do mod | Pronto (`226b466`), aguarda o dono | `tests/test_v643.py` e um teste da janela; as regras não entendem o pedido |
| 6 | RF-43, RF-44 e RF-45, texturas | Pronto, aguarda o dono | `tests/test_v650.py`, `tests/test_v707.py` e três testes da janela, com imagens geradas. A memória da placa por método só com uma placa simulada |
| 7 | RF-52, central de atividade | Pronto, aguarda o dono | `notices.py`, `tests/test_v651.py` e três testes da janela. Corrigido junto: em janela estreita o botão da navegação não abria nada |
| 8 | RF-56, RF-57, RF-58 e RF-59, instalar, acompanhar, reparar e remover ferramentas | Pronto, aguarda o dono | `toolbox.py`, `needs.py`, `studio/ui/tools.js`, `tests/test_v652.py`, um teste da janela e `scripts/verify-tools.py` com pacotes oficiais reais |
| 9 | RF-61, RF-60 e 6.20, resultados legíveis e análise guiada | Pronto, aguarda o dono | `explore.py`, `studio/ui/explore.js`, `tests/test_v660.py`, um teste da janela, e `explore.look` com o Ghidra 12.2 real em um programa próprio |
| 10 | RF-47, RF-49, RF-50 e RF-51, Drive e backup | Pronto, aguarda o dono | `backup.py`, `moves.py`, `drive.place`, `studio/ui/drive.js`, `studio/ui/backup.js`, `tests/test_v670.py` e dois testes da janela, com pasta real e Drive simulado |
| 11 | RF-54, atualizador | Pronto, aguarda uma versão publicada | `updater.py`, `studio/ui/updates.js`, `tests/test_v680.py` e um teste da janela, com GitHub e instalador simulados. O comando que fecha a janela (`quit`, em Rust) só é compilado no GitHub |
| 12 | RF-46 e 6.16, previsão de memória e histórico do computador | Pronto, aguarda uma placa real | `forecast.py`, `monitor.History`, `studio/ui/telemetry.js`, `tests/test_v690.py`, BENCHMARK seção 12 e dois testes da janela |
| 13 | RF-09 e RF-08, origem da tecnologia gráfica e edição do jogo | Pronto, aguarda o dono | `games._technologies`, `games.fresh`, `editions.py`, `compat.py`, `tests/test_v700.py`, `tests/test_v701.py` e um teste da janela, com jogos e mods criados para o teste; nenhum mod real |
| 14 | RF-53 e RF-55, movimento, workers e tempos | Pronto (`7b63600`), aguarda o dono | `tests/test_v702.py` e dois testes da janela |
| 15 | RF-36, 6.18, 6.19, 6.25, 6.26 e 6.34: arquivo inteiro nas diferenças, resultados em grupos, arquivos com nomes claros para agentes, áreas do pedido | Pronto, aguarda o dono | `checkpoints.whole`, `packages.groups`, `filecare.origin`, `choice.areas`, `tests/test_v703.py`, `tests/test_v440.py`, `tests/test_v450.py` e testes da janela. O nome da página “Builds & releases” ficou: trocar por “Resultados e pacotes” é decisão do dono |
| 16 | RF-25: modelo e esforço por função | Pronto, aguarda o dono | `modeladvice.py`: ao reler as páginas dos provedores, mude `CHECKED`. `tests/test_v704.py` |
| 17 | RF-05 e RF-06: r2modman e situação de cada mod | Pronto, aguarda o dono | `modinventory._r2`, `modinventory.state`, `tests/test_v705.py` |
| 18 | RF-11 e RF-12: tela do mod, imagens, comparação e filtros | Pronto, aguarda o dono | `moddetails.py`, `studio/ui/details.js`, `tests/test_v706.py` e um teste da janela; leitura real sem chave de Nexus, Modrinth, GameBanana e Thunderstore |
| 19 | RF-34: tarefa em um painel só | Pronto, aguarda o dono | `tests/test_v708.py` e três testes da janela, com agentes simulados |
| 20 | Versão candidata 5.2.0: número novo, instalador e atualização sobre a 5.1.0. Achado no caminho: um trabalho na fila da 5.1.0 ficava esperando para sempre depois da atualização | Pronto, aguarda o dono | `tests/test_v709.py`, `scripts/verify-update.py`: 19 tipos de dados mantidos e o trabalho da fila feito, no Linux e com os dois instaladores no Windows do GitHub, [execução 52679207673](https://github.com/reverseai001/reverseforge-ai/actions/runs/52679207673) |

No commit `4847974`, nesta máquina: 1661 testes em 118 módulos, 35 ignorados, nenhuma falha; 104 testes da janela e o visual aprovados. No GitHub, tudo passou: [execução 52676788045](https://github.com/reverseai001/reverseforge-ai/actions/runs/52676788045) e [execução 52676790931](https://github.com/reverseai001/reverseforge-ai/actions/runs/52676790931). O que o dono deve testar no Windows: [TESTES_REAIS.md](TESTES_REAIS.md), seções 5t a 5z e 6a a 6j.

## Ciclo do motor (falta a lista em aberto)
Pedido do dono de 29/12/2026, que vale acima do plano antigo mais abaixo. Números, método e decisões: [BENCHMARK.md](BENCHMARK.md).

**Onde está:** branch `claude/gifted-ramanujan-o4r396`. Ela contém todo o topo de `claude/v460-integrations` (PR #70, `93a8c6b`), os commits de integração da `main` (sem conteúdo novo) e o trabalho novo. O PR #70 pode avançar até ela sem conflito, se o dono autorizar. Nada disso está na 5.1.0 nem em um instalador.

**Pronto, com teste e medição**
| Etapa | Onde | Prova |
| --- | --- | --- |
| Inícios de função, listas completas | `ghidra_scripts/RFExport.java` | BENCHMARK, seção 2 |
| Mesmas funções em dois programas | `RFSign.java`, `match.py`, `match-runs`, `tests/test_v540.py` | seção 3 |
| Pilotos da issue #29 | `benchmarks/pilots/` | seção 4 |
| A. Evidência por função, sob demanda | `detail.py`, `knowledge-show --part`, ferramenta `show` | `tests/test_v550.py`, `scripts/verify-ghidra.sh` |
| B. Estruturas sem símbolos (inferência) | `structures.py`, `structures.json` | seção 5 |
| D. Classes C++ pelo RTTI | `classes.py` | seção 5 |
| C. Bibliotecas conhecidas | `libraries.py`, `library-make`, `library-find` | seção 6, `scripts/bench-library.py` |
| E. Pseudo-C que compila sozinho | `pseudo.py`, `pseudo-c`, `show part=c` | seção 7, etapa `swap` de `scripts/bench-engine.py` |
| O que mudou entre duas análises | `changes.py`, `knowledge-show changes --since`, `show` com `since` | seção 8, `scripts/bench-changes.py` |
| Notas que seguem para a versão nova de um programa | `guide.carry`, `notes-carry` | `tests/test_v570.py` |
| As duas linhas acima na janela: Engenharia reversa, "O que mudou de … para …" | `studio.changes`, `studio.note_carry`, `compare` em `studio/ui/pages.js` | `tests/test_v570.py` e um teste da janela |
| Análise que continua de outra, e tarefas em etapas | `ghidra.py` (`project`, `after`), `RFExport.java`, `detail.pack`, `Decompile` em `worker.py` | seção 11, `tests/test_v630.py`, `scripts/verify-continue.py` |
| Pacotes e buscas para perguntas | `evidence._fit`, `knowledge.find`, `knowledge.pack` | seção 9, `tests/test_v610.py` |
| Bibliotecas nativas de um APK | `android_native.py`, `apk-native`, `apk-native-take`, botão na página Android | `tests/test_v580.py`, `scripts/verify-android-native.sh` |
| Mod carregado por um carregador real, no Godot | `godot.py`, modelo `godot-mod`, `modinstall.ways`, `modinventory.starts` | `tests/test_v620.py`, `scripts/verify-godot-mod.py` (Godot e Godot Mod Loader reais, jogo original) |
| Conflitos por campo entre mods | `mod_merge.py`, `mod-merge`, campos em `modcheck.py` e na Oficina | `tests/test_v590.py`; só exemplos escritos, nenhum jogo real |
| APKS, XAPK e AAB como um aplicativo | `android_set.py`, `apk-parts`, botão na página Android | `tests/test_v600.py`, `scripts/verify-android-set.sh` (aapt2 e bundletool reais) |

**Testes no GitHub:** tudo passou no commit `d939418`, em [52600228921](https://github.com/reverseai001/reverseforge-ai/actions/runs/52600228921) (motor e janela, Linux e Windows) e [52600232065](https://github.com/reverseai001/reverseforge-ai/actions/runs/52600232065) (Ghidra, Android e Godot reais). No commit `d160e72`, com a análise em etapas, tudo passou também: [52605923146](https://github.com/reverseai001/reverseforge-ai/actions/runs/52605923146) e [52605926526](https://github.com/reverseai001/reverseforge-ai/actions/runs/52605926526).

**Nesta máquina, com o código do `d160e72`:** 1439 testes em 97 módulos, 34 ignorados. Um falhou (`test_v340`), foi corrigido e repetido sozinho com sucesso; a suíte inteira não rodou de novo depois. Os 86 testes da janela passaram, e `scripts/verify-continue.py` passou com o Ghidra 12.2 real.

**A sessão parou aqui em 29/12/2026, por falta de cota.** Em aberto, nesta ordem:
1. ~~Conferir a execução 52605923146.~~ Passou.
2. ~~Exportação padrão do `d160e72` contra a do `d939418`.~~ Nenhuma diferença nas 10 compilações de lz4 e pugixml que faltavam repetir. Das três que diferiam, a Lua O2-bare varia por causa do próprio Ghidra, e as outras duas não diferiram de novo; a causa daquela única vez não é conhecida. BENCHMARK, seção 9.
3. ~~Tempo e memória com a máquina livre.~~ De 14 a 29% mais lento que a 5.1.0; a Lua caiu de 60 para 29%. BENCHMARK, seção 9.
4. ~~Medir um programa grande em etapas e subir o padrão da tarefa.~~ Feito (BENCHMARK, seção 11): 6000 funções sem pedir, e **Ler o resto do programa** na janela. Um programa de 8 MB ainda não cabe na tarefa comum.
5. ~~Tempo de `match.py` acima de 2000 funções.~~ 6 s com 2925 contra 2716 e com 6000 contra 6000. Acima disso não foi medido.

**Correção de um registro antigo:** o "zlib 84/88 (95%)" da sessão anterior é o **comportamento do pseudo-C** (88 funções do zlib O2 sem símbolos alcançadas pelos casos, 84 com a mesma saída). Não é reconhecimento de bibliotecas, que só foi medido depois.

**Próximos passos, nesta ordem**
1. Terminar a lista em aberto acima. O índice não é o gargalo (0,28 s para 1246 funções); o tempo é do Ghidra.
2. Pacotes: melhoraram (65 → 82% das funções necessárias; 52 → 78% em lz4 e pugixml), mas só saem por `knowledge-pack`. Pelo MCP os agentes têm a busca nova, sem o pacote. Antes de dar essa ferramenta a eles, pese os tokens da descrição.
3. Pseudo-C: C++ com símbolos é o ponto fraco. As falhas que restam estão em BENCHMARK.md, seção 7. As que dependem da exportação (`RFExport.java`) invalidam as análises guardadas e pedem uma medição completa.
4. ModForge: `loader-runtime` está provado no Godot. Faltam Unity (BepInEx) e Unreal (UE4SS), que pedem um projeto e um motor autorizados pelo dono. Android: um aplicativo real autorizado pelo dono.
5. Qualidade das respostas com um modelo real: não medida, porque gasta a conta do dono. A medida que existe é indireta: se a evidência certa chega ao pacote do agente.
6. No fim do ciclo, o dono pediu um relatório com 9 itens e, se tudo estiver firme, uma versão nova com instalador validado que preserve os dados da 5.1.

Não ajuste o comparador, as estruturas nem o pseudo-C aos programas lz4 e pugixml: eles são a prova independente.

**Regras do dono para este ciclo:** nada de versões só visuais, abas sem capacidade nova, provedores de IA novos sem necessidade ou catálogos sem piloto. A janela só muda para expor uma capacidade nova do motor. Não integrar PRs à `main`, não reescrever o histórico, não usar serviços pagos nem contas sem autorização, não apresentar simulação como teste real.

As análises e ferramentas dos pilotos ficaram na máquina temporária da sessão e se perdem com ela. Tudo se refaz com os comandos de BENCHMARK.md. Se `gcc-14`, `clang` e `aarch64-linux-gnu-gcc` estiverem instalados, as medições usam os três.

## PRs
- **Integrados à `main`:** #51 a #62 e #75, pelo ChatGPT. A 5.2.0 entrou em 30/12/2026 com um commit de união, sem PR.
- **Aberto: #70.** Todo o conteúdo dele já está na `main`; o dono pode fechá-lo.
- **#40** já está inteiro na `main` e pode ser fechado. **#35** tem só dois documentos de desenho que não estão na `main` (`docs/STUDIO_DESIGN.md`, `docs/studio-preview.html`); o dono decide se quer guardá-los.
- Não apague nenhuma branch.

## Testes da 5.2.0
Só o que rodou de verdade.

| Teste | Resultado |
| --- | --- |
| Motor, no Linux | 1661 testes em 118 módulos, 35 ignorados, nenhuma falha |
| Janela em um navegador, com o motor real; agentes, sites, lojas, Google, placa e instaladores simulados | 104 testes no Linux e no Windows |
| Visual | 16 páginas, `VISUAL_OK`, no máximo 9,6% de diferença com o limite de 13% que o dono definiu. Desde a 5.1.0 só mudaram as referências que o dono aprovou em 29/12/2026 |
| Linux e Windows do GitHub, Python 3.11, 3.12 e 3.13, com o instalador | todos os trabalhos passaram, [execução 52676788045](https://github.com/reverseai001/reverseforge-ai/actions/runs/52676788045) |
| Ghidra, Android e Godot de verdade, com programas criados para o teste | [execução 52676790931](https://github.com/reverseai001/reverseforge-ai/actions/runs/52676790931) |
| Atualização por cima da 5.1.0, com os dois instaladores, no Windows do GitHub | nada se perdeu e a tarefa da fila terminou, [execução 52679207673](https://github.com/reverseai001/reverseforge-ai/actions/runs/52679207673) |
| Análise real do Ghidra feita pela 5.1.0 e aberta pela 5.2.0, e uma decompilação que esperava na fila | passaram, no Linux |
| Páginas de mods de Nexus, Modrinth, GameBanana e Thunderstore, sem chave; ferramentas oficiais instaladas no Windows do GitHub | lidas e instaladas de verdade |
| Studio 5.2.0 no computador do dono; RTX 5070 com a previsão de memória; assinaturas reais; Google Drive real; mod em um jogo; atualização pelo próprio Studio, que precisa de uma versão publicada | **não testado** |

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
2. Concluir a publicação da 5.2.0 na página de releases. O aviso de versão nova só funciona depois disso.
3. Escolher o nome da página “Builds & releases”: manter, ou trocar por “Resultados e pacotes”.

O visual da página **Diagnóstico** e do painel de desenvolvimento foi aprovado em 29/12/2026 e tem imagem de referência. As imagens das outras 14 páginas não mudaram. Desde 29/12/2026 o dono aceita até 13% de diferença por página em relação à imagem aprovada; acima disso, peça aprovação. As imagens de referência não são trocadas sem ele.

## Para retomar
1. Parta da `main`, em uma branch nova.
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
node studio/tests/ui.test.js                    # com Playwright, cerca de 6 minutos; ONLY="texto" roda parte, PART=0/3, 1/3 e 2/3 rodam ao mesmo tempo
node studio/tests/visual.test.js
python scripts/verify-nexus-live.py --allow-network --others     # sites reais, 20 segundos
```
Os testes completos no Linux e no Windows, com o instalador, são a ação manual **ReverseForge checks** do GitHub.
