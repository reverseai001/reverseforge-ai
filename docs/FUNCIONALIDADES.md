# O que existe e o que falta

Situação em 30/12/2026. A versão atual é a 5.2.0. As linhas marcadas **5.2.0** ou **ciclo do motor** são novas nela, e nenhum teste no computador do dono as validou ainda. Conferido no código e nos testes, em relação à [visão](VISION.md). Atualize esta página quando um estado mudar.

| Estado | Significado |
| --- | --- |
| **Validada** | Funciona e foi testada de verdade no Windows do dono ou contra o serviço real |
| **Aguarda validação** | Está pronta e passa nos testes automáticos, com simulações onde indicado; falta o uso real |
| **Parcial** | Uma parte funciona |
| **Só por comando** | O motor faz, a janela não |
| **Ausente** | Não existe |
| **Bloqueada** | Depende de algo fora do código |

O dono testou o **motor 3.1.2 com o Studio 3.0.0** e, em 29/12/2026, a **4.4.0 instalada**; o resultado está em [STATUS.md](STATUS.md). A 4.5.0 e a 4.6.0 ainda não rodaram no computador dele, mesmo quando corrigem um problema achado lá.

## Interface e projetos
| Função | Estado | Observação |
| --- | --- | --- |
| Criar projeto, importar imagens, worker local, fila, persistência | Validada | Teste do dono na 3.1.2 |
| Comparador de texturas | Validada | Correção do divisor com zoom e pan (3.4.1) aguarda validação |
| Excluir arquivos e texturas importadas | Aguarda validação | 3.5.0 |
| Escolher CPU, GPU ou automático, e ver o que foi usado de verdade | Aguarda validação | 3.5.0; GPU simulada nos testes |
| Abrir pastas e exportar resultados | Aguarda validação | 3.5.0; o Explorer não foi testado |
| Builds & releases como página completa | Aguarda validação | 3.7.0 |
| Resultados em grupos por tarefa, origem ou ferramenta, com nomes claros, busca e filtros | Aguarda validação | 5.2.0. Com poucos arquivos, só a lista aparece |
| Uma linha por computador em Workers, espera e trabalho separados, movimento só para o que acontece | Aguarda validação | 5.2.0; visto no Chromium |
| Fila: execuções e tentativas separadas, cancelar sem virar falha, arquivos de cada tarefa na lista, worker ativo sem parecer trabalhando | Aguarda validação | Issue #76, branches `claude/qa-520-p2` e `claude/qa-520-p3`; worker real no Linux. O fim dos dez minutos não foi esperado |
| Conteúdo de um MSI, um ZIP e os processadores de um APK, com exportação da lista | Aguarda validação | Issue #76, branch `claude/qa-520-p2`; arquivos criados para o teste e um MSI escrito pelo Windows. Nenhum instalador de loja foi testado |
| Conteúdo de pacotes de jogos (VBF, PAK, UTOC, ARCHIVE, BSA e BA2), com cópia de um arquivo por vez | Aguarda validação | Branch `claude/advanced-engine-a`, [PACOTES.md](PACOTES.md). Conferido com mods e projetos públicos e com repak, retoc e WolvenKit; o VBF, com arquivos nossos e, em 01/01/2027, com o pacote real do FFXII do dono: 89.415 entradas lidas, 26 ainda sem explicação |
| Tirar uma textura de um pacote em PNG ou DDS (`pack-take --as`) e trocar a da Unreal (PAK ou UTOC) por uma imagem; de outro tamanho, em PAK da Unreal 4 e em UTOC da Unreal 5 | Aguarda validação | Branch `claude/advanced-engine-a`, [MODIFICACAO.md](MODIFICACAO.md). 711 texturas de pacotes públicos vão e voltam iguais (BENCHMARK 35). Só por comando ou por um agente autorizado. Nenhum motor da Unreal carregou o resultado |
| Levar um mod para a versão nova do pacote depois de uma atualização do jogo (`pack-carry`) | Aguarda validação | Branch `claude/advanced-engine-a`, [MODIFICACAO.md](MODIFICACAO.md). Só por comando. 32 pacotes públicos, com atualizações feitas por nós |
| Trocar um arquivo dentro de um pacote (BSA, BA2 e VBF; em PAK e UTOC, um pacote pequeno à parte), com recibo e original intacto (`pack-edit`, ou a tarefa `package-change`) | Aguarda validação | Branch `claude/advanced-engine-a`, [MODIFICACAO.md](MODIFICACAO.md). Só por comando ou por um agente autorizado; ainda sem tela própria. O OpenMW, um motor aberto, mostrou a troca em um BSA. Nenhum jogo comercial foi testado, o VBF só tem arquivos nossos, e nenhum motor da Unreal abriu o pacote pequeno |
| Modelo do Skyrim (2011 e SE) e do Fallout 4 em GLB, para editar no Blender e devolver ao pacote (`pack-take --as glb`, `pack-edit`) | Aguarda validação | Branch `claude/advanced-engine-a`, [MODIFICACAO.md](MODIFICACAO.md). Por comando ou por um agente autorizado. 54 modelos públicos, conferidos pelo Nifly. Nenhum jogo mostrou o resultado |
| Movimentos do Skyrim e do Fallout 4 dentro de modelos (`.nif`) e animações de personagem do Skyrim e do Fallout 4 (`.hkx`) e do Fallout 3 e New Vegas (`.kf`) em GLB, e de volta | Aguarda validação | Branch `claude/advanced-engine-a`, [MODIFICACAO.md](MODIFICACAO.md), BENCHMARK 31 e 32. Só por comando ou por um agente autorizado. Amostras públicas pelo Blender e por outros leitores; do `.kf`, só arquivos nossos e do PyFFI. Nenhum jogo mostrou o resultado |
| Para que serve cada textura, com o que outros projetos ensinaram (`texture-purpose`, `texture-learn`) | Aguarda validação | Branch `claude/advanced-engine-a`, BENCHMARK 22. Nove projetos públicos, nenhum jogo comercial |
| Shaders de um contêiner da Unreal 5 por etapa e por material (`pack-shaders`) | Aguarda validação | Branch `claude/advanced-engine-a`, BENCHMARK 23. Um projeto público. Com o `ooz`, tira os shaders de um material em arquivos |
| Conteúdo em Oodle de pacotes da Unreal e da REDengine, com um leitor que você instala (`ooz`) | Aguarda validação | Branch `claude/advanced-engine-a`, [PACOTES.md](PACOTES.md) e BENCHMARK 24. Só leitura, testado com 24 pacotes públicos no Linux e com um no Windows do GitHub |
| Recursos, texturas, modelos e movimentos (`.anims`) da REDengine 4 (`.archive`): ver, tirar em JSON, PNG ou GLB, editar e devolver | Aguarda validação | Branch `claude/advanced-engine-a`, [MODIFICACAO.md](MODIFICACAO.md) e BENCHMARK 33. Só por comando ou por um agente autorizado. Oito mods públicos, conferidos pelo WolvenKit no Linux e no Windows do GitHub. O Cyberpunk 2077 não abriu nada |
| Texturas, malhas (também com ossos e pesos) e animações (lugar, giro e tamanho, também de figuras humanas) de um pacote da Unity: ver, tirar, editar e devolver, com o UnityPy que você instala | Aguarda validação | Branch `claude/advanced-engine-a`, [PACOTES.md](PACOTES.md) e BENCHMARK 28. Quinze pacotes públicos, no Linux, com as malhas compactadas desde `ffb5dd6`. Nem a Unity nem um jogo abriu o resultado |
| Texturas, modelos com esqueleto, materiais e movimentos do PhyreEngine (`.phyre` de FFX/X-2 HD e FFXII): ver, tirar, editar e devolver | Aguarda validação | Branch `claude/advanced-engine-a`, [MODIFICACAO.md](MODIFICACAO.md) e BENCHMARK 34. Só com arquivos nossos, conferidos pelo smbedit no Linux do GitHub e pelo ed8pkg2glb na máquina do projeto. Nenhum arquivo de um Final Fantasy foi aberto |
| Movimentos da Unreal em GLB com o esqueleto, e de volta em um pacote pequeno, com o CUE4Parse que você instala | Aguarda validação | Branch `claude/advanced-engine-a`, [MODIFICACAO.md](MODIFICACAO.md), BENCHMARK 37. Jogos públicos da 5.0, 5.4 e 5.5, um deles com 782 movimentos em ACL. Só os ossos que já se movem, no mesmo tempo. Nenhum motor da Unreal mostrou o resultado |
| Modelos da Unreal em GLB, e de volta em um pacote pequeno, com o CUE4Parse e o marauder que você instala | Aguarda validação | Branch `claude/advanced-engine-a`, [PACOTES.md](PACOTES.md), BENCHMARK 29, 30, 35, 36 e 37. Quatro projetos públicos, um da Unreal 4. Volta só com os mesmos vértices, também com pesos pintados, sem Nanite. Nenhum motor da Unreal abriu o resultado |
| Memória do que já foi lido em pacotes (`pack-study`) | Aguarda validação | Só por comando. BENCHMARK 20 |
| Texturas, materiais, modelos e shaders de um pacote (`pack-assets`) | Aguarda validação | Só por comando, ainda sem tela. BENCHMARK 19. Nenhum jogo comercial foi aberto |
| Pacote de passagem de uma etapa feita por uma pessoa em outro computador, com conferência na volta | Aguarda validação | Branch `claude/advanced-engine-a`, [JOBS.md](JOBS.md), `tests/test_handover.py`; só linha de comando, nenhuma etapa real ainda |
| Comparações e ensaios de mods guardados, com o motivo de um ZIP recusado | Aguarda validação | Issue #76, branch `claude/qa-520-p2`; confere arquivos, não prova que os mods funcionam no jogo |
| Texturas: tipo sugerido por arquivo, uma tarefa por tipo, aviso de resultado novo | Aguarda validação | Issue #76, branches `claude/qa-520-p2` e `claude/qa-520-p3`; imagens geradas. A sugestão olha nome e pixels e pode errar |
| Excluir conversas; renomear qualquer conta | Aguarda validação | 3.8.0 |
| Arrastar arquivos e importar pastas inteiras | Ausente | `studio-intake` |

## Agentes de IA
| Função | Estado | Observação |
| --- | --- | --- |
| Claude Code e Codex pela assinatura, chat no Studio | Validada | Teste do dono: respostas reais dos dois |
| Antigravity (Google) como terceiro agente: chat, equipe, modelos, esforço, permissões | Aguarda validação | 5.0; programa real testado sem conta, com um modelo simulado neste computador. Falta a sua conta. O Antigravity não informa os limites do plano ao Studio |
| Instalar ou atualizar Claude Code, Codex e Antigravity pela janela | Aguarda validação | 4.6.0, no Windows; mostra versão, endereço e soma antes. Instalação real feita no Windows do GitHub, não no do dono |
| Agentes consultam arquivos, tarefas, logs, resultados e workers | Aguarda validação | 3.6.0; corrige o que o dono encontrou |
| Equipe de IA: planejar, executar, revisar, testar | Aguarda validação | 3.3.0; na 4.4.0 a tarefa do dono parou duas vezes porque nenhum agente podia rodar o teste. Na 4.6.0 o motor roda o teste, depois do seu sim; falta repetir com as contas reais |
| Modelo e esforço por função, equipe de um agente | Aguarda validação | 4.6.0; mostra o modelo pedido e o que o programa informou. Um modelo não passa para um agente de outro programa |
| Notas compartilhadas do projeto | Aguarda validação | 3.3.0 |
| Agente escolhe as pesquisas, e o motor consulta os sites | Aguarda validação | 4.0.0, dentro da oficina; testado com agente simulado |
| Agentes pesquisam em qualquer conversa (MCP) | Aguarda validação | 4.5.0; desligada, com pergunta ou automática, em cada conversa. Serviços testados de verdade; agentes simulados |
| Recomendação com motivos, fontes, licença e permissão, guardada no projeto | Aguarda validação | 4.0.0; as notas aceitas são compartilhadas entre agentes. Desde a 4.5.0, a mesma pesquisa não sai duas vezes |
| Antigravity CLI | Ausente | `agent-antigravity`; avaliar documentação oficial |

## Mods & jogos
| Função | Estado | Observação |
| --- | --- | --- |
| Pesquisa com filtros em Nexus, Thunderstore, Modrinth, GameBanana e GitHub | Aguarda validação | 3.9.0; testada contra os cinco sites reais, falta a janela instalada |
| Lista, cartões, miniaturas, páginas, pesquisas salvas, histórico | Aguarda validação | 3.9.0 |
| Pesquisa completa, parcial, filtro local e externa separadas | Aguarda validação | 3.9.0 |
| CurseForge, mod.io e Steam Workshop na pesquisa | Aguarda validação | 4.6.0; só com a sua chave. Testada com serviços simulados; nenhuma chave real foi usada |
| ModDB | Bloqueada | Sem API pública; só link no navegador |
| Pesquisa automática com fontes escolhidas, e situação de cada fonte | Aguarda validação | 4.6.0; reconhece o jogo pelo título da loja, diz o que foi consultado, falhou ou ficou de fora. Catálogos reais conferidos com um título; a pesquisa inteira só com simulados |
| Mods já presentes no jogo: Mod Organizer 2 e Vortex | Aguarda validação | 4.6.0; só leitura: ativos, desativados, versão, conflitos de arquivo e dependências que faltam. 5.2.0: acha também o Mod Organizer 2 portátil, sem vasculhar o disco, e diz onde procurou e por que não usou. Testado com arquivos no formato desses programas, não com uma instalação real; na 5.1.0 o do dono não foi achado. Lê também r2modman e Thunderstore Mod Manager. Nexus Mods App (encerrado) e CurseForge não são lidos |
| Tela do mod e comparação | Aguarda validação | 5.2.0: imagens, exigências pelo nome, versões, licença, permissões e descrição de oito sites; até quatro mods lado a lado; **Limpar filtros**. Lido de verdade no Nexus, Modrinth, GameBanana e Thunderstore |
| Conflitos entre mods campo por campo, em JSON e INI, e a junção deles | Aguarda validação | Ciclo do motor. Até 8 mods; um conflito espera a sua decisão. Testado só com exemplos escritos, não em um jogo |
| Versões publicadas e o que declaram | Aguarda validação | Menos Nexus e GameBanana na janela |
| Central com oito seções | Aguarda validação | 4.0.0; visual aprovado pelo dono |
| Fluxo da oficina: arquivos, objetivo, análise, pesquisa, recomendação, plano aprovado, tarefa real, resultado | Aguarda validação | 4.0.0; desde a 4.5.0, um clique faz os passos aprovados em ordem e entrega os resultados à equipe |
| Começar direto, com pesquisa antes, ou pesquisando você mesmo | Aguarda validação | 4.5.0 |
| Compilar mod em C# contra as DLLs do jogo vinculado | Aguarda validação | 4.5.0; precisa do SDK do .NET. Testado com o compilador real e DLLs feitas para o teste, não em um jogo. Dependências do NuGet não são baixadas |
| Modelos: BepInEx 5 e 6, MelonLoader, Fabric, ReShade, UE4SS e outros | Aguarda validação | Quatro são novos na 4.5.0. Nenhum rodou em um jogo |
| Mods para jogos Godot com o Godot Mod Loader: reconhecer, criar, instalar, prever o que inicia e tirar | Aguarda validação | Ciclo do motor. Provado com o Godot 4.5.1 e o carregador 7.0.1 reais, em um jogo original feito para o teste no Linux; nenhum jogo de terceiros. A previsão foi igual à do carregador em 150 conjuntos sorteados, com 699 mods |
| Plano de um mod a partir do pedido, sem IA: o que faz, testes, dúvidas, limites, arquivos e como desfazer | Aguarda validação | Depois da 5.1; por regras, que não entendem o texto. Cada linha pode ser mudada e o plano vai com os arquivos |
| Criar mod por modelo, registrar permissão, comparar mods, ensaiar em cópia | Aguarda validação | 4.0.0; compara arquivos, não roda o jogo |
| Empacotar | Aguarda validação | 3.7.0; o dono criou e exportou um pacote de textura na 4.4.0. Na 4.6.0 o formulário abre preenchido, uso geral não pede jogo, e revisão, integridade e exportação têm situações separadas |
| Reconhecer engine, loaders, bibliotecas gráficas e anti-cheat de uma pasta | Aguarda validação | 4.0.0; por nomes e cabeçalhos, só leitura |
| De onde vem cada tecnologia gráfica do jogo | Aguarda validação | 5.2.0; o programa carrega, o programa cita, arquivo no lugar do Windows, veio com um mod, ou só o arquivo existe. Não diz se está ligada no jogo. Um índice antigo é reavaliado sozinho. Testado com jogos criados para o teste |
| Compatibilidade por edição (Skyrim de 2011, SE, 1.6 ou mais novo, VR) | Aguarda validação | 5.2.0; lida dos plugins, pacotes BSA e bibliotecas do SKSE do próprio mod, com os plugins de que ele precisa. O nome só avisa. Nenhum mod ou jogo real foi usado no teste |
| Compatibilidade em quatro estados | Aguarda validação | 4.2.0; declarada, inferida, desconhecida ou comprovada pelo seu teste, que deixa de valer quando o jogo muda |
| Baixar os arquivos de um mod achado | Aguarda validação | 4.6.0; lista, tamanho e verificação do site antes, soma conferida depois. Arquivos reais baixados do Modrinth, Thunderstore e GameBanana; GitHub, CurseForge, mod.io e Nexus só com simulados. Nexus entrega arquivos só a contas Premium; nos outros casos a página abre e você adiciona o arquivo |
| Biblioteca: mods do projeto, trabalhos e pacotes | Aguarda validação | 4.6.0; origem, versões, anotações, histórico, busca de arquivos mais novos e cópia em ZIP para outro projeto. Issue #76, branch `claude/qa-520-p1`: situação e integridade de cada pacote, com filtros |
| Instalar um mod no jogo, conferir e tirar, com backup | Aguarda validação | 4.6.0; lista exata antes, ensaio em cópia, originais guardados e devolvidos. Testado em uma pasta de jogo feita para o teste, não em um jogo real. Recusa jogos com anti-cheat reconhecido. Saves não entram no backup |
| Corrigir um mod existente: diagnóstico, evidências, correção, nova conferência, instalação e volta | Aguarda validação | 4.6.0; mods em .NET de um jogo vinculado. Testado com DLLs compiladas de verdade e agentes simulados, não com um mod em um jogo real |
| Importar mod e áreas selecionáveis | Aguarda validação | 4.0.0; ZIP, arquivos e pastas; 7z e RAR na 4.5.0, com o `tar` do Windows ou o 7-Zip |

## Requisitos permanentes
Pedidos do dono em 28/12/2026; o texto completo está na [visão](VISION.md). Só o que funciona na janela conta.

| Requisito | Estado | Observação |
| --- | --- | --- |
| Escolher a pasta de um jogo e ver engine, tecnologias e arquivos | Aguarda validação | 4.0.0 |
| Escolher só o executável e achar o resto | Aguarda validação | 4.2.0 |
| Achar jogos da Steam, Epic, GOG, Xbox e instalações manuais | Aguarda validação | 4.2.0; a Steam foi reconhecida no computador do dono (4.4.0). Epic, GOG e Xbox só com registros simulados. Um jogo fora das lojas é vinculado pela pasta ou pelo executável, não achado sozinho |
| Vincular a instalação sem copiar tudo | Aguarda validação | 4.2.0; só os arquivos pedidos são copiados |
| Índice local incremental com hashes | Aguarda validação | 4.2.0; SHA-256 de programas e textos. Pacotes grandes de recursos entram com tamanho e data, sem hash |
| Agentes descobrem e pedem os arquivos de que precisam | Aguarda validação | 4.2.0; testado com agentes simulados e o servidor MCP real |
| Escolha automática das ferramentas, com o motivo | Aguarda validação | 4.5.0; por regras, sem IA, então pode entender mal um pedido. Você desmarca o que não quer. Outros programas vêm com `tool-registry` |
| Versão instalada, com fonte e confiança | Aguarda validação | 4.2.0; correção à mão, nova detecção e versão desconhecida. A mais recente só aparece quando a loja a anotou; SteamDB abre no navegador, porque não permite leitura automática |
| Pesquisa manual | Aguarda validação | 3.9.0 |
| Pesquisa delegada aos agentes | Aguarda validação | 4.5.0; mods, projetos, pacotes, documentação, respostas e problemas conhecidos, com a condição de uso de cada um |
| Desenvolvimento direto, sem pesquisa | Aguarda validação | 4.5.0 |
| Fluxo do pedido ao resultado | Parcial | Do pedido até o mod compilado, o pacote a instalação com backup e a correção guiada de um mod existente; falta tudo em um só caminho (`central-flow`) |
| Saber de onde vêm os tokens | Aguarda validação | 4.1.0; medido com os programas reais e um servidor local, ver [TOKENS.md](TOKENS.md) |
| Perfis econômico, equilibrado e aprofundado | Aguarda validação | 4.1.0 |
| Ferramentas ligadas só quando servem, respostas curtas com próxima página | Aguarda validação | 4.1.0 |
| Limite de tokens por resposta e avisos | Aguarda validação | 4.1.0; para depois da chamada que passou do limite |
| Consumo por mensagem, conversa, agente, tarefa, fase, modelo, dia e projeto | Aguarda validação | 4.1.0 e 4.6.0; só o que cada programa informa. Os números ficam quando a conversa é excluída, sem textos; exporta CSV |
| Limite de tokens para uma tarefa inteira | Aguarda validação | 4.6.0; conferido antes de cada resposta da equipe |
| Resumo e compactação | Parcial | Conversa nova com um extrato da anterior; não há resumo por modelo |
| Cache de pesquisas e análises entre agentes | Aguarda validação | 4.5.0; pesquisas guardadas de 1 a 14 dias, conforme o tipo, por projeto |
| Sino com o que espera você, o que trabalha e o histórico do que terminou | Aguarda validação | 5.2.0. O histórico fica neste computador (até 400) e limpar não apaga tarefas; sem avisos do Windows e sem pausar |
| Log central, estruturado, com níveis e correlação | Aguarda validação | 4.3.0; janela, motor, workers, agentes, MCP, internet, Google Drive, nuvem e hardware. O log de um worker em outro computador fica naquele computador; aqui aparece só o resultado da tarefa |
| Página Diagnóstico com filtro e pesquisa | Aguarda validação | 4.3.0; texto, parte, projeto, período, gravidade e operação; limite de espaço e modo detalhado por 30 minutos |
| Detecção de encerramento inesperado e relatório | Aguarda validação | 4.3.0; motor, worker, instalação e nuvem. O fim inesperado da própria janela fica no log dela, mas não gera relatório |
| Pacote ZIP com SUMMARY.md, sem segredos, com prévia | Aguarda validação | 4.3.0; a ocultação usa regras e pode falhar, por isso cada parte é mostrada antes |
| Exportar com o motor parado | Aguarda validação | 4.3.0; botão no aviso de motor parado e `"ReverseForge Studio" --diagnostics PASTA`, sem Python nem janela |
| Desenvolvimento persistente, com etapas, subtarefas e dependências | Aguarda validação | 4.4.0; o plano vira etapas, cada uma com revisão própria. Um agente trabalha por vez, mesmo quando duas etapas não dependem uma da outra |
| Checkpoints, diferenças e restauração | Aguarda validação | 4.4.0; depois de cada resposta, antes de cada mudança arriscada e quando você quiser. Arquivo acima de 512 MB fica fora, e isso é dito |
| Iniciar, pausar, continuar, parar, repetir, pular, restaurar, encerrar | Aguarda validação | 4.4.0 |
| Transferir uma etapa ou o trabalho para outro agente | Aguarda validação | 4.4.0; testado entre Claude Code e Codex simulados, falta com as contas reais |
| Dois agentes nunca mudam os mesmos arquivos sem coordenação | Aguarda validação | 4.4.0; pastas separadas, trava por conversa, aviso quando duas tarefas fazem o mesmo arquivo e junção com nova revisão |
| Agentes compilam o que escrevem e corrigem pelos erros | Aguarda validação | 4.6.0; C# para jogos Unity, na Equipe de IA e na oficina. Compilador real, agentes simulados. Só o compilador roda; compilar não prova que funciona no jogo |
| Equipe proposta a partir do objetivo, com limites e estimativa | Aguarda validação | 4.8.0; regras simples, sem chamar um modelo. 5.2.0, uma pergunta propõe um agente e uma rodada, e limites escritos no texto ("sem internet") são aplicados. A estimativa de tokens só aparece quando este projeto já tem tarefas medidas |
| Perguntas sobre anotações, arquivos e tarefas respondidas sem IA | Aguarda validação | 5.2.0. No Chat e em **Nova tarefa**. As regras leem português e inglês e, na dúvida, deixam a pergunta seguir para o agente |
| Agente que recebe só as anotações, sem ferramentas | Aguarda validação | 5.2.0. Uma chamada, com agentes simulados; tokens reais não medidos |
| Equipe recebe só o que mudou em cada rodada | Aguarda validação | 4.8.0; medido em bytes com agentes simulados. Tokens e qualidade com modelos reais não foram testados |
| Uso real de processador, memória, disco e placa em cada tarefa | Aguarda validação | 4.8.0; conferido com uma carga de tamanho conhecido. Falta uma placa NVIDIA real |
| Worker na nuvem: o que falta, tarefas que servem e custo antes de criar | Aguarda validação | 4.8.0; Google simulado. Hoje a criação está bloqueada: a `main` está em 3.1.2 e o worker precisa da mesma versão |
| Chat sem projeto | Aguarda validação | 4.8.0; pasta própria, sem acesso aos projetos; agentes simulados |
| Tamanho da interface e largura em monitores grandes | Aguarda validação | 4.8.0; falta ver o zoom na janela real do Windows |
| Lista de ferramentas, com licença, permissões e a prova de que funcionam | Aguarda validação | 4.9.0; JADX, ILSpy e compilador C# reais testados no Linux. Falta no Windows |
| Instalar várias ferramentas de uma vez, com pacotes oficiais conferidos | Aguarda validação | 5.2.0. Pacotes reais instalados e testados no Linux; Android SDK e Visual C++ continuam manuais |
| Andamento real da instalação, parar e retomar de onde parou | Aguarda validação | 5.2.0. Downloads reais no Linux. Na etapa de pacotes do Python não há porcentagem, porque o `pip` não informa |
| Reparar, atualizar, remover e mostrar a pasta de uma ferramenta | Aguarda validação | 5.2.0. Só o que o ReverseForge instalou pode ser removido |
| Quais mods o BepInEx, o UE4SS ou o SKSE do jogo iniciaria, e por que não | Aguarda validação | 4.9.0; testado com DLLs e pastas próprias. Falta um jogo real. Mods que o Mod Organizer 2 só junta ao iniciar o jogo não aparecem |
| Engenharia reversa passo a passo: o que é o arquivo, qual análise serve e por quê, índice em páginas, evidências ligadas ao trecho, relatório | Aguarda validação | 4.9.0; testado com arquivos próprios e um worker real no Linux. Falta o uso com um programa do proprietário. Issue #76, branch `claude/qa-520-p1`: formato desconhecido, tarefa cancelada e importações corrigidos |
| Análise guiada por objetivo: plano, achados, significado, o que não se sabe e o próximo passo, sem escolher ferramentas | Aguarda validação | 5.2.0. Regras, sem IA; o trecho sugerido para um pedido em português é um palpite. Provada com o Ghidra real em um programa próprio no Linux |
| Resultados legíveis: relatório da tarefa em frases, trecho com linhas e busca, fatos e estruturas em tabelas, até onde a análise foi | Aguarda validação | 5.2.0; testado com programas escritos para o teste |
| Android passo a passo: separar um conjunto de APKs, evidências, requisitos, funções com exemplos, lógica, projeto e compilação | Aguarda validação | 4.9.0; APK próprio e respostas do agente escritas pelo teste. Não há teste em aparelho nem emulador |
| Pasta inteira de texturas: o que cada uma é e com que certeza, grupos, plano, amostra, lote com pausa e retomada, comparação e cópia | Aguarda validação | 4.9.0; testado com imagens geradas e um worker real no Linux. Scan amplo de seis mapas na pasta do dono passou em Windows. Os papéis dos mapas e o agrupamento foram corrigidos; falta o lote na RTX pelo Studio (6t) |
| Texturas: comparar métodos em texturas da própria pasta, refazer ou tirar uma só, e montar o plano a partir de uma frase | Aguarda validação | 5.0, em construção; a frase usa palavras fixas, sem IA e sem tokens. Os números dizem a fidelidade ao original, não a beleza |
| Texturas: histórico de cada textura, comparar dois resultados, excluir um só, e escolher no lote arquivo por arquivo | Aguarda validação | 5.2.0; testado com imagens geradas e um worker real no Linux |
| Texturas: memória de cada método e o que os resultados preservaram (normais, máscaras, recorte, transparência, DDS) | Aguarda validação | 5.2.0; medido em imagens geradas no Linux. A memória da placa só com uma placa simulada |
| Tarefa de IA em um painel só: decidir plano e resultado, ler a conversa, ver registros e pendências sem trocar de tela | Aguarda validação | 5.2.0; só com agentes simulados |
| Aceitar como está quando as rodadas acabam, sem pagar outra rodada | Aguarda validação | 5.2.0; só com agentes simulados |
| Diferença de um arquivo com o arquivo inteiro antes e depois, números de linha e busca | Aguarda validação | 5.2.0 |
| Arquivos para agentes com nome claro, origem e estimativa de tokens | Aguarda validação | 5.2.0. A estimativa é pelo tamanho, não uma medição |
| Modelo e esforço recomendados por função, com motivo, alternativas, fonte e data | Aguarda validação | 5.2.0. Testado com programas simulados; nenhuma conta real foi consultada |
| Painel de desenvolvimento | Aguarda validação | 4.4.0; em **Equipe de IA**, **Abrir painel**. Os testes são os que os agentes contam; o Studio não os repete |
| Cotas por conta, com janelas, renovação, fonte e hora | Aguarda validação | 4.4.0; avisos e ponto de parada configuráveis, com checkpoint antes. Desde a 4.7.0 cada janela mostra fonte, hora e se o número ainda vale; o que o programa não informa aparece como desconhecido. O Claude Code (2.1.273 ou mais novo) é consultado por `/usage`, sem chamar um modelo; **com uma assinatura real isso ainda não foi testado**. Limite por modelo aparece só quando o programa informa. Não há retomada automática depois da renovação |
| Checkpoint enquanto o agente ainda escreve | Aguarda validação | 4.7.0; só quando os arquivos estão parados. Texto que não chegou e raciocínio interno não são recuperáveis |
| Backup do projeto inteiro, restauração em outra pasta | Aguarda validação | 4.7.0; pasta de verdade nos testes, **Google Drive só simulado** |
| Versões do backup: dar nome, conferir com resultado guardado, excluir uma só, abrir a pasta | Aguarda validação | 5.2.0; pasta de verdade nos testes, **Google Drive só simulado** |
| Limpar registros, trabalhos, equipes e fila | Aguarda validação | 4.7.0; mostra o que sai antes, e resultados ficam a menos que você escolha |
| Tirar um projeto da lista, mover para a lixeira, restaurar, excluir de vez | Aguarda validação | 4.7.0; o jogo vinculado, os backups e o Google Drive não são tocados. Nada é apagado sozinho |
| Testes de recuperação | Aguarda validação | 4.4.0; motor morto de verdade, escrita interrompida, estado e checkpoint danificados, duas tarefas ao mesmo tempo. O desligamento do computador só foi simulado |

## Engenharia reversa e ferramentas
| Função | Estado | Observação |
| --- | --- | --- |
| Inspeção estática | Validada | Workers locais do dono |
| Decompilar com Ghidra pelo Studio | Aguarda validação | Ghidra real testado no GitHub, não pelo dono |
| Continuar a análise de um programa grande sem começar de novo | Aguarda validação | Ciclo do motor. Por comando (`decompile --project` e `--after`), até 20000 funções. Uma tarefa com mais de 1000 funções trabalha em etapas e volta de onde parou. Sem número, lê até 6000, e a janela oferece ler o resto. Conferido com o Ghidra real em programas pequenos |
| Levar a decompilação ao índice | Aguarda validação | 4.5.0; sozinho, quando a tarefa termina |
| Mapa de classes, chamadas, textos e dependências, sem ferramenta extra | Aguarda validação | 4.5.0; .NET, Java, Android, PE e ELF. Em programas nativos, só importações, exportações e textos |
| Código-fonte de .NET e Java pelo Studio | Aguarda validação | 4.5.0; com ILSpy ou JADX instalados. Testado com os dois programas reais |
| Buscar funções, classes e textos no índice | Aguarda validação | Desde a 4.5.0, em todos os programas do projeto de uma vez. No ciclo do motor: se nada tem todas as palavras, mostra o que tem a maioria |
| Bibliotecas nativas de um APK | Aguarda validação | Ciclo do motor. Na página Android e por comando: processador, páginas de 16 KB e a ligação entre métodos Java e funções; a biblioteca extraída segue para o Ghidra |
| APKS, XAPK, APKM e AAB lidos como um aplicativo só | Aguarda validação | Ciclo do motor. Conferido com aapt2 e bundletool em um exemplo original; nenhum arquivo de loja foi testado |
| javap e pacotes Android | Parcial | Por comando; na janela, identidade do APK, mapa e código |
| angr, símbolos PDB e DWARF, comparação de comportamento | Só por comando | |
| Código de máquina, blocos, fluxo de dados e chamadas de uma função, sob demanda | Só por comando | Ciclo do motor. Os agentes pedem pela ferramenta `show`; a janela não mostra |
| Estruturas em programas sem símbolos | Só por comando | Ciclo do motor. Inferência, com o duvidoso marcado; tamanhos e campos medidos em [BENCHMARK.md](BENCHMARK.md) |
| Classes C++ em programas sem símbolos | Só por comando | Ciclo do motor. Só com RTTI no programa |
| Funções de bibliotecas conhecidas | Só por comando | Ciclo do motor. Precisa de uma referência feita com `library-make`; o produto não traz nenhuma |
| Pseudo-C que compila sozinho | Só por comando | Ciclo do motor. Compilar não prova que faz o mesmo; as ressalvas de cada função dizem onde duvidar |
| O que mudou entre duas versões de um programa, e as anotações que continuam valendo | Aguarda validação | Ciclo do motor. Na página Engenharia reversa, por comando e para os agentes. As duas versões precisam ter sido decompiladas |
| Pacote de evidências para uma pergunta | Só por comando | Ciclo do motor, `knowledge-pack`; medido em [BENCHMARK.md](BENCHMARK.md), seções 9 e 14. Não é oferecido aos agentes, porque não lhes traz mais evidência que `search` e `show` |
| Mapa rápido de funções, chamadas e textos de um programa nativo | Aguarda validação | Branch `claude/advanced-engine-a`. Tarefa `map`, que os agentes pedem por `job_submit` e consultam no índice; a janela mostra a tarefa, mas ainda não a oferece. Windows x86 e x64, Linux x64 e ARM64; medido só com compiladores GNU ([BENCHMARK.md](BENCHMARK.md), seção 13) |
| Lista de ferramentas de fora por tecnologia, com licença, estado e critério | Só por comando | Branch `claude/advanced-engine-a`. `integrations` e [INTEGRACOES.md](INTEGRACOES.md): 79 ferramentas, a maioria **só pesquisada** |
| Tarefas, tamanhos e instalação só do que falta | Aguarda validação | 3.4.0 |
| Registro com capacidade, licença, permissões e teste | Parcial | `tools-needs` e `capabilities` cobrem parte; `tool-registry` |
| BepInEx, SKSE, UE4SS, Fabric, Forge | Só por comando | Leitura por comando; os modelos estão na janela. Não rodam em um jogo |
| Do mapa rápido ao Ghidra, sozinho (`map` com `deepen`) e só funções escolhidas (`decompile` com `functions`) | Aguarda validação | Branch `claude/advanced-engine-a`. O motor escolhe entre o programa inteiro e até 40 funções, e guarda o motivo ([JOBS.md](JOBS.md)). O código das funções escolhidas é um pouco menos exato que o da análise inteira ([BENCHMARK.md](BENCHMARK.md), seção 15) |
| Nova versão de um programa: achar em segundos o que não mudou e mandar ao Ghidra só o resto (`map` com `since`) | Aguarda validação | Branch `claude/advanced-engine-a`. Conferido contra o ligador em programas de código aberto ([BENCHMARK.md](BENCHMARK.md), seção 17); nenhum jogo real ainda. A janela não o oferece |
| Quatro profundidades (rápida, direcionada, profunda, completa) e quanto falta de cada programa | Aguarda validação | Branch `claude/advanced-engine-a`. Por comando e para os agentes ([JOBS.md](JOBS.md)) |
| Memória técnica permanente, consultada antes de cada leitura | Aguarda validação | Branch `claude/advanced-engine-a`. Por comando e para os agentes; sem tela ([MEMORIA.md](MEMORIA.md)) |
| Divergências entre o Ghidra e o mapa rápido | Aguarda validação | Branch `claude/advanced-engine-a`. `show` avisa na função e `show differences` lista todas, com os dois lados |
| Rizin e rz-ghidra | Ausente | Medidos, não integrados. O Rizin ajuda em ARM de 32 bits e continua candidato; o rz-ghidra usa o descompilador do próprio Ghidra ([ARQUITETURA.md](ARQUITETURA.md), seção 3b) |
| x64dbg, Cutter, AssetRipper, UABEA, FModel, UnrealPak, Blender | Ausente | Uma por vez, depois do registro |

## Gráficos e modernização
| Função | Estado | Observação |
| --- | --- | --- |
| Ampliação Lanczos pelo Studio | Validada | 512 para 1024, teste do dono |
| PBRify V4 e PBRify SPAN V4 na RTX 5070, 2x e 4x, com DDS BC3 | Validada | 01/01/2027, 5.2.0 no Windows do dono; arquivos conferidos pelo GPT ([TESTES_REAIS.md](TESTES_REAIS.md), 7). **Nenhum jogo mostrou o resultado** |
| Diagnóstico sem janela: placa, CUDA, formatos DDS, modelos, pacotes e worker (`doctor`), e ambientes iguais sem duplicar nada (`tools-align`) | Aguarda validação | Branch `claude/advanced-engine-a`, [FERRAMENTAS.md](FERRAMENTAS.md). Quatro modelos reais só no processador. Falta a RTX 5070 (6u) |
| Texturas do pacote do jogo aos ZIPs com uma receita e um comando, com retomada depois de pausa ou queda (`texture-pipeline`) | Aguarda validação | Branch `claude/advanced-engine-a`, [TEXTURE_PACKS.md](TEXTURE_PACKS.md). Só por comando, API ou MCP. Testado com arquivos nossos e modelos reais no processador; nenhum jogo comercial foi lido (6u) |
| Lotes 2x para o chaiNNer, com chain pronta, conferência do que volta e ZIP por categoria (`chainner`); a sequência inteira em um comando (`go`, `produzir.ps1`); engines do TensorRT feitas aqui ou por você, opcionais | Aguarda validação | Branch `claude/advanced-engine-a`, [CHAINNER.md](CHAINNER.md). Só por comando. Testado com o chaiNNer 0.26.1 real no processador, Linux e Windows, com imagens nossas. TensorRT só com substitutos; o dono compilou uma engine e rodou uma imagem na RTX 5070, mais lenta que o PyTorch. Falta o lote do FFXII e o jogo (6v) |
| Inventário de um pacote com o classificador inteiro, provas do próprio jogo e precisão medida em uma amostra que você rotula (`chainner inventory`, `texture-sample`) | Aguarda validação | Branch `claude/advanced-engine-a`, [RECONHECIMENTO.md](RECONHECIMENTO.md). Só por comando. Testado com arquivos próprios; **a precisão no FFXII ainda não foi medida** |
| Modelos opcionais que olham a textura e dizem material ou objeto, usados por todo inventário e toda classificação (`texture-vision`: DINOv2, DINOv3, SigLIP 2) | Aguarda validação | Branch `claude/advanced-engine-a`, [RECONHECIMENTO.md](RECONHECIMENTO.md), 8. Só por comando, API ou MCP. Medido em 2.889 figuras públicas, no processador. DINOv2 e DINOv3 rodaram no FFXII real na RTX 5070 (BENCHMARK 52); falta medir o acerto com os rótulos do dono (6w) |
| Poucas figuras rotuladas valem para as parecidas, com uma amostra separada que mede (`texture-vision pick` e `teach`) | Aguarda validação | Branch `claude/advanced-engine-a`. Medido em figuras públicas. Falta o dono (6w) |
| Um modelo que conversa sugere, sem decidir, o que sobrou (`texture-vision ask`: Qwen3-VL 4B ou 8B) | Aguarda validação | Branch `claude/advanced-engine-a`. O 4B real rodou no GitHub, sem placa, e acertou 62% dos materiais: por isso só sugere. O 8B não foi testado (6w) |
| Um agente conduz o trabalho de texturas: planejar, começar, pausar e conferir (`texture_work` do MCP) | Aguarda validação | Branch `claude/advanced-engine-a`, [MCP.md](MCP.md). Só com `mcp-allow --work`. Testado com um servidor real; nenhum modelo de linguagem participou |
| Fila, log, recibo, resumo e manifesto dizem o modelo que fez cada textura, e uma conferência os compara (`texture-set check`) | Aguarda validação | Branch `claude/advanced-engine-a`. A lista de tarefas do Studio mostrava Lanczos para modelos de IA; corrigido. Falta a RTX 5070 (6u) |
| UltraSharp V2 e RealisticRescaler no mesmo fluxo; modelo trazido do seu disco (`texture-models --import`) | Aguarda validação | Branch `claude/advanced-engine-a`. Modelos reais no processador; falta a placa (6s) |
| Perfis editáveis por conteúdo, material, finalidade e objetivo (`texture-profile`), e original preservado quando não há modelo | Aguarda validação | Branch `claude/advanced-engine-a`. No Studio: criar, copiar, mudar e excluir perfis e regras, também só para uma pasta. Preferências de olho, não medidas. Testado em um navegador real com imagens nossas |
| Liberar espaço de texturas: testes, resultados antigos, a outra escala, trabalho interrompido, vistas 3D e o que já está em ZIPs, com o tamanho antes (`texture-set clean`) | Aguarda validação | Branch `claude/advanced-engine-a`. No Studio e por comando; só sai o que a lista mostrou |
| Usar modelos que já estão em pastas suas, sem copiar nem baixar (`texture-models --folder`) | Aguarda validação | Branch `claude/advanced-engine-a`. No Studio e por comando. Uma pasta com 22 modelos foi reconhecida assim no Linux, e um deles rodou |
| Roughness, AO, height e metalness com IA, presos aos valores do original (`--maps ai`) | Aguarda validação | Experimental, só a pedido. BENCHMARK 43: fica mais perto do verdadeiro em cerca de metade dos mapas. Mapas empacotados são recusados |
| Real-ESRGAN na RTX 5070 | Parcial | O teste isolado passou (PR #52), e em 01/01/2027 o dono ampliou uma textura real do FFXII com `x2plus` e `x4plus`. **O fluxo completo pelo Studio atual não foi testado** |
| Lista de modelos de IA para texturas, com autor, licença e hash (`texture-models`), e o método certo para cada textura conforme o objetivo (`texture-advice`) | Aguarda validação | Branch `claude/advanced-engine-a`. 22 modelos, com o UltraSharpV2; 20 medidos em materiais públicos; a resposta diz se é medida aqui, deduzida ou hipótese. Na RTX, pelo motor, rodaram o Real-ESRGAN, o PBRify V4 e o PBRify SPAN V4; no laboratório do dono, 16 de 16 modelos (TESTES_REAIS, checkpoint 6p) |
| Separar texturas por objeto, tipo de mapa e material, com confiança e motivo, e corrigir em grupo (`texture-kinds`) | Aguarda validação | Branch `claude/advanced-engine-a`, [TEXTURE_PACKS.md](TEXTURE_PACKS.md). Pacotes de conhecimento para FFXII, Skyrim, REDengine, RE Engine, Hedgehog Engine 2, Source 2 e Unreal. No Studio e por comando. Texturas nossas; nenhum jogo comercial foi lido |
| Um agente de IA sugere o que as texturas mostram e um plano, e a pessoa decide (ferramenta `textures` do MCP) | Aguarda validação | Branch `claude/advanced-engine-a`, [MCP.md](MCP.md). Testado com arquivos nossos; nenhum modelo de IA participou |
| Escala e modelo por categoria, material, mapa ou textura (`texture-set settle --rules`) | Aguarda validação | Branch `claude/advanced-engine-a`. No Studio e por comando. Testado com o UltraSharpV2 real no processador |
| Texturas prontas em mods separados por categoria, mapa, material ou escala, com conferência e volta (`texture-packs`) | Aguarda validação | Branch `claude/advanced-engine-a`. No Studio e por comando; tirar texturas do pacote do jogo, só por comando. Instalado e desfeito em um jogo de teste nosso; nenhum jogo comercial abriu um |
| Prévia 3D com todos os métodos lado a lado, mesma luz e mesmo zoom, e nomes escondidos (`texture-trial`; no Studio, **Ver em 3D**) | Aguarda validação | Testada em um navegador real no Linux e no Windows do GitHub, com imagens nossas; a prévia independente 2x foi aberta no Windows do dono e a 4x foi gerada. Falta o fluxo completo pelo Studio do dono |
| Mapa normal, de rugosidade ou de altura feito só da cor (`texture-map`), e para que lado vai o verde de um mapa normal (`normal-convention`) | Só por comando | Os mapas feitos são um palpite: em 30 materiais ficaram mais longe do real que um mapa liso |
| DDS, mipmaps, BC7, mapas básicos | Só por comando | |
| Monitor de CPU, GPU e memória | Validada | |
| Relatório do PresentMon | Aguarda validação | Falta uma captura real |
| Gravar tempos de quadro pela janela | Aguarda validação | 4.6.0; usa o PresentMon que você baixou, sem entrar no jogo. Testado com um substituto; nenhuma gravação real foi feita |
| Histórico de CPU, RAM, GPU, VRAM, temperatura e potência | Aguarda validação | 4.6.0; só o que o Windows e o driver informam. 5.2.0: de 2 minutos a 1 hora, com hora, tarefas e tabela CSV |
| Previsão de memória e tempo antes de ampliar uma textura | Aguarda validação | 5.2.0; medida no processador. A conta da placa vem de uma só tarefa do dono |
| Comparar desempenho antes e depois | Aguarda validação | 4.6.0; na janela, com três capturas de cada lado para dizer que melhorou ou piorou. Capturas simuladas |
| Próximo passo de um trabalho, do pedido ao pacote: plano, arquivo, instalação, teste, desempenho | Aguarda validação | 5.1; compilador, fila, instalação e pacote reais, em um jogo criado para o teste |
| O que dá para modernizar em um jogo, com motivos e limites | Aguarda validação | 5.0; dez áreas, por regras sobre o índice do jogo, sem modelo. Testado com pastas de jogo criadas para o teste |
| Especialista guiado: do jogo e do pedido até ver a mudança no jogo, um passo simples por vez (`specialist-start`, `specialist-go`, `specialist-tell`) | Aguarda validação | Branch `claude/advanced-engine-a`, [MODIFICACAO.md](MODIFICACAO.md). Texturas maiores, e modelos, movimentos e imagens mudados pela pessoa. Só por comando. Três jogos públicos da Unreal até o pacote conferido (BENCHMARK 35); nenhum foi aberto |
| De um pedido em palavras a um pacote com texturas maiores e com os modelos, movimentos e imagens que a pessoa mudou, com plano, motivos, conferência e volta (`graphics-plan`, `graphics-run`, ou a tarefa `package-graphics`) | Aguarda validação | Branch `claude/advanced-engine-a`, [MODIFICACAO.md](MODIFICACAO.md). Só texturas, em BSA, BA2, VBF e pacotes da Unity (com o UnityPy instalado pelo dono). Por comando, por um agente autorizado ou no Studio, em Texturas IA, **Pacote de jogo**. Um mod público; nenhum jogo mostrou o resultado |
| Defeitos de uma ampliação apontados no recibo: cor trocada, borrão, emenda, halo e outros | Aguarda validação | Branch `claude/advanced-engine-a`, BENCHMARK 25. Não diz se ficou bonito. Só no recibo, ainda sem tela |
| RenderDoc | Ausente | `capture-import` |
| FSR, XeSS, shaders, iluminação, PBR em jogos | Ausente | Depende da engine e de um projeto autorizado |
| DLSS | Bloqueada | Precisa do SDK, de um projeto autorizado e de GPU compatível |

## Nuvem, Drive e integrações
| Função | Estado | Observação |
| --- | --- | --- |
| Conectar ao Drive e consultar espaço | Validada | Por comando, na conta do dono |
| Enviar, baixar, retomar e verificar arquivos | Aguarda validação | 4.6.0. Na 5.1.0 o dono enviou 22 arquivos, fez um backup e o restaurou no Drive real; retomar depois de uma queda ainda não foi testado lá |
| Velocidade e tempo que falta de um envio | Aguarda validação | 5.2.0. Na 5.1.0 os números estavam errados. A correção só foi testada com um Drive simulado |
| Lista do Drive separada em Originais e Resultados, com filtros, pesquisa e o link da pasta | Aguarda validação | 5.2.0; só com um Drive simulado. Miniaturas do que está neste computador |
| Procurar, baixar e instalar uma versão nova do Studio | Aguarda validação | 5.2.0. Só com um GitHub e um instalador simulados: nenhuma versão está publicada. O instalador não tem assinatura de editor |
| Conectar, ver o espaço próprio e desconectar pela janela | Aguarda validação | 4.6.0; ainda falta um envio real na conta do dono |
| Chave do Nexus no cofre do Windows | Validada | `credential-check nexus` aceita; por comando |
| Página Integrações e APIs | Aguarda validação | 4.6.0; adicionar, testar, trocar e remover chaves de seis serviços |
| Token do GitHub para mais pesquisas | Aguarda validação | 4.6.0; usado só para o que é público |
| Workers temporários no Google Cloud | Bloqueada | Pronto com simulação; precisa da aprovação da lista (`gcp-pilot`) |
