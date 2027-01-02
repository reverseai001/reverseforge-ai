# Diretrizes do proprietário: modernização gráfica (31/12/2026)

Texto do proprietário, na íntegra. Vale junto com a [issue #78](https://github.com/reverseai001/reverseforge-ai/issues/78) e não substitui nada anterior. O estado de cada ponto está no [ROADMAP.md](ROADMAP.md) e em [HANDOFF.md](HANDOFF.md), não aqui.

Continue o desenvolvimento na branch "claude/advanced-engine-a", preservando todas as orientações anteriores da issue #78.

Os avanços até o commit "82c6d18" estão alinhados com nossos objetivos. O primeiro fluxo funcional de modificação gráfica, a reconstrução de pacotes, o suporte às texturas da Unreal, a preservação de mods entre versões e os ganhos da memória permanente representam marcos importantes.

Além das tarefas já planejadas, incorpore as seguintes diretrizes ao desenvolvimento.

## 1. Modelos 3D, esqueletos e animações
Prossiga com a investigação e implementação do suporte ao formato NIF, inicialmente com foco no Skyrim e posteriormente nas demais tecnologias prioritárias.

Investigue ferramentas e bibliotecas gratuitas e open source, como Nifly, PyNifly, NifSkope, Blender, Assimp e outras alternativas pertinentes.

Avalie a capacidade de:

- Interpretar a geometria e a topologia dos modelos.
- Identificar vértices, normais, tangentes e coordenadas UV.
- Compreender materiais e texturas associadas.
- Identificar esqueletos, ossos, pesos e hierarquias.
- Interpretar animações e suas dependências.
- Exportar para formatos editáveis.
- Importar modificações e reconstruir recursos originais ou autorizados.
- Validar a integridade estrutural e visual.
- Preservar informações desconhecidas durante alterações.

Evite desenvolver do zero aquilo que ferramentas existentes já fazem com qualidade, desde que suas licenças sejam compatíveis.

Utilize uma arquitetura modular que permita compartilhar conhecimentos e funcionalidades entre formatos e engines diferentes.

## 2. Inteligência avançada para texturas
Não limite o motor à extração, conversão e substituição de imagens.

Precisamos que ele compreenda a finalidade de cada textura e consiga recomendar ou selecionar automaticamente o tratamento apropriado.

Implemente ou aperfeiçoe a identificação de:

- Albedo e diffuse maps.
- Normal maps.
- Roughness e metallic maps.
- Ambient occlusion.
- Height e displacement maps.
- Emissive maps.
- Máscaras e canais combinados.
- Transparências.
- Interfaces, fontes e elementos 2D.
- Texturas de personagens, vegetação, terrenos e objetos.
- Espaços de cores, formatos de compressão e mipmaps.

Combine informações estruturais, materiais associados, nomes, características dos pixels, metadados e conhecimento armazenado.

Não dependa exclusivamente dos nomes dos arquivos.

Investigue classificadores locais leves e gratuitos quando houver benefícios comprováveis.

## 3. Aprimoramento gráfico por IA
Revise todas as ferramentas de aprimoramento de imagens já integradas ao ReverseForge antes de acrescentar novas.

Investigue alternativas gratuitas e modelos locais, incluindo Real-ESRGAN, ESRGAN, SwinIR, Spandrel, chaiNNer, ONNX Runtime, TensorRT e outras soluções pertinentes.

Nosso computador principal possui uma RTX 5070. A arquitetura deverá aproveitar adequadamente a aceleração por GPU, sem tornar a GPU obrigatória para todas as operações.

O objetivo é que o motor consiga:

- Escolher o método de aprimoramento conforme o tipo de textura.
- Selecionar modelos de IA apropriados.
- Recomendar fatores de ampliação.
- Preservar transparências e canais especiais.
- Evitar alterações inadequadas em normal maps e mapas de propriedades físicas.
- Processar milhares de texturas em lotes.
- Controlar VRAM e RAM.
- Detectar resultados defeituosos.
- Comparar visualmente os resultados.
- Reconstruir formatos e pacotes compatíveis.
- Armazenar quais métodos apresentaram melhores resultados.

Não presuma que um único modelo de IA seja ideal para todas as texturas.

Prepare benchmarks reproduzíveis e deixe os testes específicos da RTX 5070 para quando meu computador estiver disponível.

## 4. Engenharia reversa de shaders e renderização
O resultado de apenas 5 shaders interpretados entre 1.080 amostras demonstra uma limitação importante que merece investigação adicional.

Não considere essa área encerrada apenas porque SPIRV-Cross, SPIRV-Tools e DXC apresentaram cobertura insuficiente.

Investigue a causa da baixa cobertura:

- Formatos de armazenamento.
- Contêineres específicos das engines.
- Bytecode DXBC e DXIL.
- SPIR-V.
- Etapas e variantes de shaders.
- Metadados de compilação.
- Referências entre shaders e materiais.
- Compressão suportada.
- Estruturas específicas de cada versão da engine.

Determine se o problema está nas ferramentas, na extração, na identificação dos formatos ou na estrutura das amostras utilizadas.

Avalie ferramentas como RenderDoc, PIX, DXC, SPIRV-Tools, SPIRV-Cross, vkd3d-shader e alternativas relevantes.

Explore também a integração entre análise estática e captura gráfica em execução, utilizando projetos próprios ou autorizados.

O objetivo de longo prazo é compreender suficientemente o pipeline gráfico para auxiliar em modificações envolvendo iluminação, sombras, reflexos, materiais, pós-processamento e outras técnicas de renderização.

Não prometa modernização automática de qualquer jogo sem evidências.

Não contorne DRM, proteções ou mecanismos de acesso.

## 5. Aprendizado cumulativo integrado
Cada nova capacidade deverá alimentar a memória permanente do ReverseForge, quando tecnicamente apropriado.

O motor deverá aprender e armazenar:

- Características de formatos e versões.
- Estruturas de modelos.
- Padrões de materiais.
- Associações entre recursos.
- Métodos de identificação de texturas.
- Estratégias de aprimoramento gráfico.
- Características de shaders.
- Compatibilidade de ferramentas.
- Resultados positivos e negativos.
- Métricas de desempenho.
- Erros conhecidos e suas soluções.

Implemente progressivamente a identificação de similaridades entre conteúdos, além da comparação por hashes exatos.

Diferencie conhecimento específico de um jogo, conhecimento compartilhado por uma engine e conhecimento generalizável.

A memória deve ser consultada automaticamente, possuir evidências, níveis de confiança, versionamento e mecanismos de correção.

Não confunda cache de arquivos com aprendizado técnico generalizável. Precisamos dos dois.

Demonstre que o conhecimento adquirido em um projeto pode beneficiar outro projeto compatível, inclusive quando os arquivos não são idênticos.

## 6. Fluxo integrado de modernização gráfica
Evolua progressivamente para um fluxo no qual o usuário possa solicitar, em linguagem natural, uma modificação gráfica e o motor consiga:

1. Identificar a tecnologia utilizada.
2. Consultar seu conhecimento acumulado.
3. Analisar os recursos disponíveis.
4. Identificar estruturas e dependências.
5. Determinar a viabilidade da solicitação.
6. Selecionar ferramentas e métodos.
7. Elaborar um plano de execução.
8. Extrair os recursos necessários.
9. Realizar as modificações autorizadas.
10. Reconstruir os arquivos e pacotes.
11. Validar o resultado.
12. Preparar a instalação e a restauração.
13. Registrar o aprendizado obtido.

Não crie apenas uma interface que simule esse fluxo. Cada etapa precisa estar vinculada às capacidades reais do motor.

Quando uma operação não for suportada, o sistema deverá explicar o motivo e indicar as alternativas disponíveis.

## 7. Integração com os agentes de IA
Garanta que as novas funcionalidades possam ser efetivamente utilizadas pelos agentes conectados ao ReverseForge.

Os agentes deverão conseguir consultar as evidências, solicitar análises especializadas, utilizar ferramentas disponíveis, propor modificações, acompanhar o worker e retomar tarefas interrompidas.

Priorize o processamento determinístico pelo motor local, utilizando os modelos de linguagem para interpretação, planejamento e decisões que realmente necessitem de inteligência adicional.

Evite enviar grandes quantidades de dados brutos aos modelos quando o motor puder selecionar, resumir ou consultar localmente as informações relevantes.

Nosso objetivo também é reduzir substancialmente o consumo de tokens e créditos.

## 8. Prioridades tecnológicas
Mantenha o foco nas seguintes tecnologias:

- Unreal Engine 4 e 5.
- Unity.
- Creation Engine, especialmente Skyrim e Fallout 4.
- REDengine.
- Tecnologias utilizadas pelos jogos Final Fantasy relevantes ao projeto.

Não priorize Unreal Engine 1, 2 e 3 neste momento.

Entretanto, preserve uma arquitetura suficientemente extensível para adicionar novas tecnologias futuramente.

## 9. Testes, otimização e qualidade
Continue realizando testes independentes e reproduzíveis, mas evite campanhas excessivamente longas e repetitivas sem benefício funcional significativo.

Priorize:

- Testes de ponta a ponta.
- Validação em motores gráficos reais.
- Comparações com ferramentas independentes.
- Testes com recursos próprios ou devidamente autorizados.
- Análise incremental.
- Reutilização de conhecimento.
- Paralelismo controlado.
- Aceleração por GPU quando vantajosa.
- Controle de memória.
- Prevenção de regressões.
- Recuperação de tarefas interrompidas.

Diferencie claramente funcionalidades implementadas, experimentais, simuladas e validadas em execução real.

## 10. Continuidade permanente no GitHub
Registre integralmente estas orientações na issue #78 e nos documentos arquiteturais, roadmap e HANDOFF.md.

Incorpore as novas tarefas ao planejamento existente, sem apagar pendências anteriores e sem duplicar funcionalidades.

Não é necessário concluir tudo em uma única sessão. Entretanto, cada sessão deverá deixar o projeto em um estado verificável, permitindo que outro agente continue sem depender do histórico da conversa.

Publique os avanços progressivamente na branch de desenvolvimento.

Mantenha todas as restrições anteriores: sem merge na main, publicação de releases, serviços pagos ou aumento de recursos da VM sem minha autorização.

Não interrompa o desenvolvimento enquanto aguarda meus testes locais no Skyrim e no FFXII.

Continue implementando, integrando, testando e documentando.

Nossa prioridade é construir um motor de engenharia reversa e modernização gráfica verdadeiramente inteligente, modular, cumulativo e eficiente, e não simplesmente uma coleção de ferramentas externas reunidas em uma interface.

# Pedido do dono de 01/01/2027: retomada

> Retome o desenvolvimento da issue #78 a partir do último checkpoint publicado na branch claude/advanced-engine-a.
>
> Leia o HANDOFF.md, ROADMAP.md, DIRETRIZES.md, EXPERIMENTOS.md e os registros da issue antes de continuar. Preserve todos os avanços e não repita pesquisas ou experimentos já concluídos sem justificativa técnica.
>
> Continue autonomamente com:
>
> 1. Esqueletos, pesos, modelos e animações da Unity e Unreal Engine 4/5.
> 2. Ampliação das capacidades de leitura, interpretação, modificação e reconstrução da REDengine.
> 3. Continuidade das integrações previstas para Final Fantasy.
> 4. Validação independente das modificações, utilizando motores abertos, ferramentas consolidadas e amostras públicas autorizadas sempre que possível.
> 5. Evolução da memória cumulativa e do reaproveitamento de conhecimento entre jogos.
> 6. Desenvolvimento do agente especialista, MCP e automação dos fluxos completos.
>
> Priorize o motor e sua independência da interface gráfica. Adie novas telas e integrações visuais não essenciais, mantendo apenas correções necessárias e contratos de comunicação estáveis.
>
> Não espere pelos testes no meu computador para avançar nas tarefas que podem ser realizadas na VM ou no GitHub. Registre separadamente tudo que depender de jogos instalados ou da minha RTX 5070.
>
> Evite ciclos intermináveis de otimização quando já houver resultados satisfatórios. Priorize ganhos concretos de capacidade, qualidade, confiabilidade e autonomia.
>
> Publique checkpoints frequentes, atualize a documentação e continue com as próximas tarefas autorizadas, sem merge na main, releases ou gastos adicionais.

# Pedido do dono de 01/01/2027: PhyreEngine, Unity e as próximas tarefas

> Autorizo o commit das alterações descritas, o envio para a branch claude/advanced-engine-a e a execução dos testes da PhyreEngine e da Unity no GitHub, incluindo a compilação e execução do smbedit.
>
> Antes disso, confira o diff, a procedência, a licença, a versão fixa e a integridade das dependências externas, bem como as permissões dos workflows. Utilize os mecanismos oficiais de aprovação e não contorne bloqueios de segurança. Se o bloqueio persistir, informe exatamente o que depende da minha intervenção.
>
> Priorize a VM para desenvolvimento, compilação e testes experimentais, utilizando o GitHub principalmente para validação de integração e compatibilidade entre Linux e Windows.
>
> Após a validação, continue autonomamente com as próximas tarefas autorizadas da issue #78, incluindo:
>
> - Ampliação do suporte à PhyreEngine e aos Final Fantasy.
> - Esqueletos, modelos, materiais e animações.
> - Reaproveitamento de conhecimento entre jogos e engines.
> - Memória persistente e aprendizado cumulativo.
> - Agente especialista, MCP e automação dos fluxos completos.
>
> Mantenha a prioridade absoluta no motor, independentemente da interface gráfica.
>
> Continue registrando resultados, limitações, evidências e checkpoints no GitHub.
>
> Sem merge na main, releases, serviços pagos ou publicação de arquivos proprietários dos jogos.

# Pedido do dono de 01/01/2027: ed8pkg2glb e as tarefas seguintes

> Autorizo a execução do ed8pkg2glb na versão fixa c076d638, exclusivamente para validação independente dos esqueletos, pesos e animações da PhyreEngine, utilizando arquivos de teste próprios ou amostras públicas autorizadas.
>
> Priorize a execução na VM, em ambiente isolado, sem privilégios elevados, sem acesso a credenciais e com permissões mínimas. Confira a procedência, licença, integridade do código e dependências antes da execução. Utilize os mecanismos oficiais de aprovação e não contorne eventuais bloqueios de segurança.
>
> Após concluir essa validação, continue autonomamente com as próximas tarefas da issue #78:
>
> - Animações Legacy e Humanoid da Unity.
> - Formato KF e demais formatos de animação pendentes.
> - Ampliação das capacidades da Unreal Engine 4/5, REDengine e Final Fantasy.
> - Integração das novas capacidades ao fluxo de modernização gráfica.
> - Memória cumulativa, reaproveitamento de conhecimento e aprendizado entre jogos.
> - Agente especialista, MCP e automação dos fluxos completos.
>
> Continue pesquisando ferramentas abertas e integrações legítimas que apresentem benefícios concretos, respeitando as licenças e restrições dos respectivos projetos.
>
> Não concentre esforços na interface gráfica neste momento. O motor deve permanecer totalmente independente dela.
>
> Não espere pelos testes no meu computador para avançar nas demais tarefas. Registre os testes locais pendentes, publique checkpoints e mantenha a documentação e a issue #78 atualizadas.
>
> Preserve todas as restrições anteriores: sem merge na main, releases, gastos adicionais ou publicação de arquivos proprietários.

# Pedido do dono de 01/01/2027: texturas e materiais com IA, testes reais no FFXII e reconciliação

> Continue autonomamente o desenvolvimento avançado do ReverseForge na branch claude/advanced-engine-a, preservando tudo o que já foi construído.
> O ChatGPT auditou diretamente o GitHub, a issue #78, o roadmap e os resultados do CI. O checkpoint verificado está no commit 3d0a9e0, com 189 commits à frente da main e testes gerais Linux e Windows aprovados.
>
> 1. Auditoria e continuidade
>
> Antes de implementar, consulte AGENTS.md, issue #78, roadmap.json, ROADMAP.md, HANDOFF.md, STATUS.md, BENCHMARK.md, MEMORIA.md, DIRETRIZES.md, TESTES_REAIS.md e TEXTURE_UPSCALE.md.
> Reconcilie os estados das tarefas e diferencie rigorosamente:
>
> - Somente pesquisado.
> - Implementado.
> - Testado com fixtures próprias.
> - Testado com arquivos públicos autorizados.
> - Validado por ferramenta independente.
> - Validado em uma engine ou jogo real.
> - Pendente ou bloqueado.
>
> Não refaça funcionalidades já existentes. Corrija divergências entre documentação, código e roadmap.
>
> 2. Novas evidências dos testes reais
>
> Já realizamos testes no meu computador com Final Fantasy XII TZA, na cópia de laboratório da branch:
>
> - Leitura de 89.415 entradas do VBF real, header_agrees=true e damaged=26. Investigue essas 26 ocorrências, sem presumir corrupção.
> - Reconhecimento de 49 de 50 texturas na busca por crystal.
> - Substituição externa de texturas PhyreEngine confirmada visualmente no Portão Sul de Rabanastre.
> - Redimensionamento de uma textura BC3 de 1024 para 2048, com 12 mipmaps, confirmado dentro do jogo.
> - GPU RTX 5070 com PyTorch CUDA e Spandrel funcional.
> - Real-ESRGAN x2plus e x4plus executados sobre uma textura do FF12.
> - Comparação: Lanczos 1,14 s; x2plus 7,22 s; x4plus 10,85 s.
> - A avaliação demonstrou que a diferença após reduzir à resolução original é insuficiente para determinar a qualidade visual de um remaster.
>
> Registre esses resultados como validações parciais reais. Não declare que o VBF reconstruído, os modelos, esqueletos e animações do FF12 foram validados no jogo.
> A RTX 5070 também já havia passado no teste de 28/12/2026. Atualize as pendências desatualizadas do roadmap.
>
> 3. Inteligência avançada de texturas e materiais
>
> Amplie as funcionalidades existentes de texture-purpose, texture-model-benchmark, upscale-choice, texture-adapters, texture-versions, texture-batch, memory-similar e graphics-flow.
> Quero que o motor consiga descobrir, avaliar, comparar e recomendar a melhor IA para cada material, textura, compressão, engine, arquitetura, objetivo e hardware.
> Não limite o motor a Real-ESRGAN ou Lanczos.
> Priorize estudos e pilotos com:
>
> - PBRify Upscaler V4 (DAT2).
> - PBRify NormalV3 (SPAN).
> - PBRify RPLKSRd V3.
> - PBRify SPAN.
> - HDCube e HDCubeCompact.
> - RealisticRescaler.
> - LSDIRplusC.
> - NomosUniDAT2.
> - Outros modelos especializados e recentes, quando houver justificativa.
>
> Fontes principais: https://github.com/Kim2091/PBRify_Remix, https://github.com/Kim2091/Kim2091-Models/releases, https://openmodeldb.info/collections/c-pbrify
> Utilize como referência de qualidade visual o mod PS2 HD Texture Pack For PC do Final Fantasy XII: https://www.nexusmods.com/finalfantasy12/mods/443
> O objetivo é desenvolver um pipeline próprio de modernização, não copiar assets ou código de mods. Respeite licenças, procedência e permissões.
> Diferencie upscale, restauração, geração de normais, specular, roughness, height, máscaras, alpha e materiais PBR. Preserve as convenções e os formatos de cada engine.
> Implemente um catálogo versionado de modelos, com licença, proveniência, arquitetura, finalidade, compatibilidade, escala, hash dos pesos e resultados conhecidos.
>
> 4. Benchmark e seleção automática
>
> Melhore o benchmark para avaliar fidelidade e qualidade perceptual separadamente.
> Inclua materiais variados, compressões reais de jogo, atlas, bordas UV, transparência, mapas de dados, normais, mipmaps, tempo, VRAM, halos, artefatos e consistência após conversão.
> Compare todos os métodos de forma equivalente, incluindo Lanczos. Não determine o vencedor apenas pela diferença de pixels ou PSNR.
> Aproveite o comparador existente no Studio e estude a integração de prévias 3D com iluminação controlada, zoom sincronizado e comparação entre vários métodos, evitando a necessidade de abrir o jogo para cada teste.
> Guarde resultados e recomendações na memória permanente existente, distinguindo evidência de hipótese.
>
> 5. Continue também as demais pendências
>
> Não abandone o desenvolvimento das outras capacidades do motor. Priorize:
>
> - Formatos adicionais e limitações reais da PhyreEngine e Final Fantasy.
> - Hierarquia de esqueletos da REDengine e animações SIMD, quando houver amostra legítima.
> - Especialista guiado conduzindo casos completos de modelos e animações pelo MCP.
> - Validações de runtime em projetos próprios ou autorizados.
> - Memória cumulativa entre jogos baseada também em estruturas, materiais e técnicas.
>
> Enquanto faço os testes locais, prossiga com as tarefas independentes, preparando comandos únicos, relatórios sanitizados e critérios objetivos para os testes que dependam de mim.
>
> 6. Registro e entrega
>
> Atualize docs/roadmap.json como fonte de verdade, regenere ROADMAP.md e atualize STATUS, HANDOFF, BENCHMARK, MEMORIA, INTEGRACOES, ARQUITETURA e TESTES_REAIS conforme necessário.
> Registre commits, testes executados, testes pulados, resultados negativos, limitações, pendências e próximos passos na issue #78.
> Trabalhe em etapas funcionais com checkpoints. Não encerre o desenvolvimento apenas por uma validação depender do meu computador.
> Continue sem merge na main, sem releases, sem gastos e sem publicar arquivos proprietários dos jogos.
> Implemente, teste e avance. Não se limite a documentar novas ideias.

# Pedido do dono de 01/01/2027: pesquisa e arquitetura de remasterização modular de texturas

Guardado palavra por palavra; só a marcação das listas mudou. Vale como diretriz permanente, junto com as anteriores.

> ReverseForge Engine — Pesquisa e arquitetura de remasterização modular de texturas
>
> Incorporar os requisitos abaixo às diretrizes permanentes do projeto, sem interromper ou descartar os avanços atuais.
>
> 1. Pesquisa aprofundada antes da implementação
>
> Antes de desenvolver um sistema próprio de classificação de texturas, realizar uma investigação aprofundada na internet sobre soluções existentes, incluindo:
>
> - GitHub, GitLab, Nexus Mods, ModDB, OpenGameArt, fóruns especializados, comunidades de modding, documentação técnica, artigos científicos e Hugging Face.
> - Projetos de remasterização de texturas de jogos antigos e modernos.
> - Mods de texturas HD e 4K que já organizam seus arquivos por personagens, terrenos, arquitetura, vegetação, céu, armas, armaduras e materiais.
> - Projetos que já realizaram inventário, catalogação ou classificação das texturas de Final Fantasy XII.
> - Investigar também outros Final Fantasy, Skyrim, Fallout, Cyberpunk 2077, The Witcher 3, Resident Evil, Metal Gear, GTA, Dark Souls, Elden Ring, Tales of e outros jogos relevantes.
> - Bancos de dados, manifestos, planilhas, listas de arquivos, hashes, identificadores, caminhos internos e mapeamentos produzidos pelas comunidades.
> - Ferramentas existentes de extração, classificação, visualização, processamento e reintegração de texturas.
> - Sistemas de classificação automática de imagens, reconhecimento de materiais, segmentação semântica, embeddings visuais e modelos multimodais executáveis localmente.
> - Métodos de identificação automática de normal maps, albedo, roughness, metalness, AO, height e mapas multicanal.
> - Métodos utilizados por modders experientes para preservar a identidade artística dos jogos durante a remasterização.
>
> Não limitar a pesquisa aos projetos mais populares. Investigar também ferramentas antigas, projetos abandonados, forks, discussões em issues, documentação de engenharia reversa e soluções pouco conhecidas que possam conter conhecimento relevante.
>
> Para cada descoberta relevante, registrar:
>
> - Fonte e link original.
> - Licença e permissões de reutilização.
> - Jogos e engines suportados.
> - Funcionalidades disponíveis.
> - Qualidade e confiabilidade das classificações.
> - Possibilidade de integração direta, adaptação, interoperabilidade ou implementação independente.
> - Limitações e evidências práticas.
> - Custo computacional e requisitos de hardware.
>
> Priorizar o reaproveitamento legal de soluções existentes em vez de reinventar funcionalidades já consolidadas.
>
> Não presumir que um mod disponível publicamente autoriza a redistribuição de seus arquivos, texturas, código ou bancos de dados. Respeitar licenças, permissões e termos das plataformas.
>
> 2. Sistema híbrido de classificação
>
> Desenvolver uma arquitetura que combine, conforme disponibilidade:
>
> - Conhecimento existente das comunidades.
> - Bancos de dados e classificações previamente validadas.
> - Nomes e caminhos dos arquivos.
> - Metadados internos do jogo.
> - Relações entre texturas, materiais, modelos 3D e objetos.
> - Análise de canais e propriedades matemáticas das imagens.
> - Reconhecimento visual por IA.
> - Similaridade visual e detecção de duplicatas.
> - Correções e avaliações humanas.
>
> A classificação deve possuir nível de confiança, proveniência e justificativa. Não forçar classificações quando não houver evidências suficientes.
>
> Permitir que o motor aprenda com as correções do usuário e reutilize esse conhecimento em projetos futuros, sem tratar automaticamente uma preferência pessoal como verdade universal.
>
> Organizar o conhecimento em adaptadores e knowledge packs reutilizáveis por jogo, engine, formato e família de jogos.
>
> 3. Organização multidimensional das texturas
>
> Classificar simultaneamente por:
>
> Categoria do objeto:
>
> - Chão e terrenos.
> - Céu e nuvens.
> - Arquitetura.
> - Vegetação.
> - Água.
> - Personagens.
> - Pele, rostos, olhos e cabelos.
> - Roupas e armaduras.
> - Armas.
> - Criaturas.
> - Objetos.
> - Interface.
> - Efeitos visuais.
> - Outros ou não identificados.
>
> Tipo de mapa:
>
> - Albedo/Diffuse.
> - Normal.
> - Roughness.
> - Metalness.
> - Ambient Occlusion.
> - Height/Displacement.
> - Specular.
> - Emissive.
> - Opacity.
> - Mapas multicanal.
>
> Tipo de material:
>
> - Pedra.
> - Madeira.
> - Tecido.
> - Metal.
> - Pele.
> - Cabelo.
> - Couro.
> - Vidro.
> - Areia.
> - Terra.
> - Água.
> - Outros materiais.
>
> Preservar as relações entre mapas pertencentes ao mesmo material ou objeto.
>
> 4. Remasterização por IA em 2x e 4x
>
> - Permitir saída 2x ou 4x, selecionável globalmente, por categoria, material, tipo de mapa ou textura individual.
> - Permitir manter determinadas texturas originais.
> - Diferenciar escala nativa do modelo e escala final de saída.
> - Permitir seleção automática ou manual do modelo de IA.
> - Priorizar UltraSharpV2, PBRify Upscaler V4 e PBRify Upscaler SPAN V4 no perfil de remasterização visual, conforme nossos benchmarks e avaliações humanas.
> - Incorporar os resultados das avaliações humanas já realizadas no laboratório local do FFXII.
> - Não recomendar Lanczos ou outros interpoladores convencionais como solução final de remasterização por IA. Mantê-los apenas como controles científicos e operações auxiliares quando tecnicamente necessários.
> - Não descartar outros modelos promissores sem avaliação comparativa.
> - Permitir perfis de fidelidade ao original, modernização visual e maior liberdade criativa.
> - Preservar canais, transparência, formatos, mipmaps, convenções de normal maps e estrutura necessária à reintegração.
> - Não inventar informações em mapas técnicos sem sinalizar os riscos e permitir validação.
> - Utilizar cache, hashes e reaproveitamento de resultados para evitar processamento duplicado.
>
> 5. Exportação modular de mods
>
> Permitir gerar automaticamente:
>
> - ZIPs separados por categoria.
> - ZIPs separados por tipo de mapa.
> - ZIPs separados por material.
> - ZIPs separados por escala 2x ou 4x.
> - Pacotes completos.
> - Pacotes personalizados combinando diferentes categorias, modelos de IA e escalas.
>
> Os arquivos deverão estar preparados para instalação manual ou distribuição em plataformas como Nexus Mods, respeitando as particularidades de cada jogo e gerenciador de mods.
>
> Implementar:
>
> - Manifestos.
> - Checksums.
> - Versionamento.
> - Dependências.
> - Instruções de instalação.
> - Detecção de conflitos e sobreposições.
> - Validação da estrutura interna dos pacotes.
> - Desinstalação e restauração segura dos originais.
> - Identificação de alternativas mutuamente exclusivas, como versões 2x e 4x da mesma textura.
>
> Permitir que os usuários instalem pacotes independentes na ordem que desejarem, sempre que tecnicamente possível.
>
> 6. Arquitetura e prioridades
>
> Toda essa funcionalidade deverá existir prioritariamente no ReverseForge Engine, independentemente da interface gráfica, sendo acessível por CLI, MCP, agentes de IA e futuramente pelo Studio.
>
> O Final Fantasy XII será nosso caso prático de validação, mas a arquitetura deverá ser universal, extensível e reutilizável.
>
> Não criar uma solução rígida ou exclusiva para FFXII.
>
> Antes de iniciar uma implementação extensa:
>
> 1. Pesquisar profundamente as soluções existentes.
>
> 2. Documentar as descobertas e respectivas licenças.
>
> 3. Identificar o que já existe no próprio ReverseForge.
>
> 4. Comparar alternativas de integração e implementação.
>
> 5. Validar as soluções mais promissoras com experimentos reais.
>
> 6. Implementar progressivamente o que apresentar benefícios concretos.
>
> 7. Registrar testes, limitações, resultados e próximos passos no GitHub.
>
> Não utilizar a pesquisa como justificativa para paralisar o desenvolvimento. Trabalhar incrementalmente, preservar os avanços atuais e continuar autonomamente nas tarefas que não dependam de validação humana.
>
> O objetivo não é apenas criar um upscaler, mas construir um motor inteligente de produção, organização, remasterização e distribuição de mods, capaz de aproveitar o conhecimento acumulado pelas comunidades de modding.

# Pedido do dono de 01/01/2027: validação independente do GPT e as texturas em três dimensões

> Continue o desenvolvimento do ReverseForge a partir da implementação existente, sem reconstruir funcionalidades que já estão operacionais.
> Validação independente realizada pelo GPT
> Foram analisados os arquivos reais produzidos pelo ReverseForge 5.2.0 no pacote integration-20270101-190001.zip.
> Confirmado:
>
> * RTX 5070 com execução CUDA.
> * PBRify Upscaler V4 DAT e PBRify SPAN V4 funcionando em 2x e 4x.
> * Quatro execuções de IA bem-sucedidas.
> * Seis arquivos DDS BC3 verificados, incluindo cabeçalhos, dimensões e tamanho das cadeias de mipmaps.
> * 512×512 com 10 níveis e 1024×1024 com 11 níveis.
> * Integridade SHA-256 das seis texturas originais preservada.
> * Visualizador 3D operacional.
> * Banco SQLite íntegro.
>
> Desempenho registrado:
>
> * DAT 2x: 1,03 s.
> * DAT 4x: 1,20 s.
> * SPAN 2x: 0,11 s.
> * SPAN 4x: 0,27 s.
> * VRAM reservada DAT: aproximadamente 3.310 MiB.
> * VRAM reservada SPAN: aproximadamente 470 MiB.
>
> Problemas identificados
>
> 1. O classificador em lote reduz roughness, metalness, AO e height à classe genérica data.
> 2. Os seis mapas pertencentes ao mesmo material procedural foram registrados com identificadores de materiais separados.
> 3. O planejamento padrão ainda utiliza x4plus, contrariando as preferências estabelecidas nos benchmarks do usuário.
> 4. UltraSharp V2 e RealisticRescaler ainda não estão disponíveis no mesmo fluxo integrado.
> 5. O comparador inclui Lanczos obrigatoriamente. O usuário não deseja utilizá-lo como opção de produção ou comparação visual obrigatória.
>
> Implementar ou corrigir
>
> * Classificação em três dimensões independentes: finalidade do mapa, tipo de material e categoria de conteúdo.
> * Finalidades: albedo, diffuse, normal, roughness, AO, height, metalness, emissive, opacity, máscaras e mapas empacotados.
> * Materiais: pedra, madeira, tecido, metal, pele, vegetação, vidro e outros.
> * Categorias: chão, paredes, arquitetura, céu, personagens, roupas, armas, objetos, vegetação, interface e efeitos.
> * Agrupamento correto dos mapas pertencentes ao mesmo material.
> * Perfis editáveis por categoria, material, finalidade e objetivo, respeitando as avaliações visuais realizadas pelo usuário.
> * Suporte local aos quatro modelos prioritários: PBRify Upscaler V4 DAT, PBRify SPAN V4, UltraSharp V2 e RealisticRescaler.
> * Respeitar licenças, especialmente para modelos importados localmente pelo usuário. Não redistribuir pesos sem permissão.
> * Manter PBRify Normal V3 como gerador especializado, fora da categoria dos upscalers.
> * Permitir escolher resolução final 2x ou 4x, informando quando 2x é produzido por inferência nativa 4x seguida de redução.
> * Não utilizar Lanczos ou Real-ESRGAN silenciosamente como fallback dos perfis personalizados. Se não houver modelo adequado, preservar o original e informar ao usuário.
> * Preservar canais, alpha, convenções de normal maps, espaço de cor, mipmaps e formatos do destino.
> * Implementar planejamento, estimativa de espaço, processamento em lote retomável e ZIPs modulares com manifesto, dependências e detecção de conflitos.
> * Permitir exclusão seletiva dos resultados temporários após a validação.
>
> Antes de definir classificações específicas de jogos e engines, pesquisar profundamente documentação, GitHub, Reddit, Nexus Mods e projetos de modding existentes. Aproveitar conhecimentos verificáveis sobre nomenclatura, formatos e organização sem redistribuir assets protegidos.
> Não substituir os resultados visuais dos benchmarks do usuário por rankings exclusivamente baseados em PSNR ou SSIM.
> Atualizar ROADMAP, STATUS, TESTES_REAIS, TEXTURE_UPSCALE e os documentos pertinentes, distinguindo explicitamente:
>
> * Implementado.
> * Testado automaticamente.
> * Testado em hardware real.
> * Validado independentemente.
> * Validado dentro do jogo.
> * Parcialmente funcionando.
> * Pendente.
>
> Criar testes de regressão para os problemas encontrados e fornecer um comando PowerShell único para a próxima validação local.
> Manter o trabalho na branch de desenvolvimento. Não publicar release nem realizar merge na main automaticamente.

# Pedido do dono de 02/01/2027: texturas de ponta a ponta no Studio

> Continue o desenvolvimento a partir do checkpoint 28a9b1f. O GPT conferiu os testes hospedados no GitHub e confirmou a aprovação do motor, upscale e Studio no Linux e Windows. Enquanto você trabalha, realizaremos a validação integrada dos quatro modelos na RTX 5070.
> 1. Finalizar a integração com o ReverseForge Studio
> Priorize disponibilizar pela interface gráfica as funcionalidades existentes no motor, sem exigir PowerShell para operações comuns:
>
> * Seleção entre os quatro modelos principais.
> * Escolha de resolução 2x ou 4x.
> * Criação, edição, exclusão e seleção de perfis.
> * Regras por objeto, material, tipo de mapa e textura individual.
> * Classificação automática e correção manual.
> * Comparação visual 2D e 3D.
> * Processamento em lote, progresso, pausa e retomada.
> * Geração de pacotes ZIP modulares e identificação de conflitos.
> * Limpeza seletiva de resultados antigos, temporários e caches, com indicação do espaço recuperável.
>
> Reutilize as funções já existentes no motor, evitando duplicação de lógica.
> 2. Incorporar minhas avaliações anteriores
> Não utilizar uma classificação global baseada exclusivamente em PSNR, SSIM ou MAE. Minha avaliação visual nos benchmarks anteriores foi:
> Texturas de cor:
>
> * Pedra: PBRify Upscaler V4, seguido de UltraSharp V2.
> * Madeira: PBRify Upscaler V4, seguido de UltraSharp V2.
> * Tecido: UltraSharp V2.
> * Metal: PBRify Upscaler V4 como resultado preferido; UltraSharp V2 como alternativa fiel; RealisticRescaler como alternativa criativa.
> * PBRify SPAN V4 como alternativa rápida e leve.
>
> Mapas escalares:
>
> * Madeira roughness, AO e height: UltraSharp V2.
> * Pedra AO: UltraSharp V2, seguido de PBRify V4.
> * Pedra height: PBRify V4, seguido de SPAN V4.
> * Tecido roughness: nenhum resultado satisfatório.
> * Tecido AO e height: PBRify V4.
> * Metal roughness e height: UltraSharp V2.
> * Metal AO e metalness: PBRify V4.
> * Metalness sintético: UltraSharp V2, seguido de SPAN V4.
> * Roughness sintético: PBRify V4.
>
> Registre essas avaliações como preferências visuais do proprietário, não como medições quantitativas inventadas.
> Implemente perfis editáveis com essas preferências iniciais, permitindo alterações posteriores e sem tratar os resultados como universais para todos os jogos.
> 3. Mapas PBR
> Permita experimentalmente o uso explícito dos modelos selecionados em roughness, AO, height e metalness, com visualização comparativa e controles de segurança.
> Preserve os canais, valores físicos, máscaras, espaço de cor e convenções dos mapas normais. Não aplique modelos de cor indiscriminadamente a mapas vetoriais ou canais empacotados.
> Não gere mapas normais automaticamente a partir da cor como padrão. Os testes anteriores demonstraram limitações.
> Não utilizar Lanczos como método padrão de remasterização. Manter o original quando não existir uma alternativa de IA adequada e avisar o usuário.
> 4. Organização modular
> Implemente na interface a organização e exportação independente por categoria:
>
> * Chão e terreno.
> * Arquitetura.
> * Céu e nuvens.
> * Vegetação.
> * Personagens, pele e cabelo.
> * Roupas, armas e equipamentos.
> * Interface e efeitos.
> * Albedo, normal, roughness, AO, height e metalness.
>
> Permitir variantes 2x e 4x, exportação completa ou seletiva, com manifestos, dependências, conflitos e compatibilidade com gerenciadores de mods.
> 5. Eficiência e armazenamento
> Reutilizar os quatro arquivos de modelos que já estão instalados. Permitir indicar uma ou mais pastas existentes, sem downloads ou duplicação desnecessária dos pesos.
> Não instalar classificadores adicionais pesados nem novos modelos de upscale sem minha autorização.
> Não extrair ou reconstruir arquivos grandes quando uma operação seletiva e arquivos soltos forem suficientes.
> 6. Documentação e roadmap
> Consolidar o PR #79 com o roadmap atual, resolvendo conflitos e preservando as evidências anteriores.
> Diferenciar claramente:
>
> * Benchmark isolado de modelos na RTX 5070.
> * Validação integrada pelo ReverseForge.
> * Testes automatizados.
> * Validação visual.
> * Validação dentro do jogo.
>
> Já validamos diretamente diversos modelos na RTX 5070 usando PyTorch e Spandrel. Não confundir isso com a validação pelo novo fluxo integrado, que estamos realizando agora.
> Não marcar novamente como pendentes os benchmarks já concluídos. Registrar apenas as novas integrações que ainda exigem validação.
> 7. Critérios de conclusão
> Execute testes automatizados e testes reais da interface, utilizando materiais originais de teste e os modelos já disponíveis.
> Em caso de falha, investigue a causa em vez de simplesmente flexibilizar os critérios de aprovação.
> Não expanda para outras engines ou áreas não relacionadas enquanto a parte de texturas não estiver funcional de ponta a ponta no Studio.
> Mantenha o desenvolvimento na branch atual, sem publicar release ou mesclar na main. Ao terminar, apresente commits, testes, funcionalidades efetivamente integradas e o que ainda depende da minha validação local.

# Pedido do dono de 02/01/2027: motor independente da interface gráfica

> A partir desta etapa, altere a prioridade do desenvolvimento do ReverseForge AI para o motor independente da interface gráfica.
> O Studio deve ser um cliente opcional do motor. Toda funcionalidade relevante deve poder ser executada por CLI, API Python ou MCP, permitindo que agentes de IA conduzam projetos completos sem interação gráfica.
> Considere todos os testes e preferências já registrados em DIRETRIZES.md, TESTES_REAIS.md e no roadmap. Não repita benchmarks concluídos nem descarte as escolhas anteriores do proprietário.
> Prioridades:
>
> 1. Consolidar os ambientes locais de execução e as dependências. Atualmente o gpu-env do FF12-Lab possui etcpak 0.9.15, mas o venv-texturas utilizado pelo worker do Studio não possui etcpak. Eliminar divergências de configuração, sem duplicar desnecessariamente bibliotecas e modelos.
> 2. Criar ou aprimorar um diagnóstico headless completo de GPU, CUDA, formatos DDS, modelos, dependências e capacidade dos workers.
> 3. Validar pausa, retomada, checkpoints e reaproveitamento de arquivos concluídos, incluindo lotes executados na GPU.
> 4. Garantir que logs, receipts, filas e manifestos identifiquem o modelo efetivamente utilizado. A interface chegou a identificar tarefas de IA como Lanczos, embora os logs confirmassem os modelos corretos.
> 5. Integrar classificação, agrupamento de materiais, perfis, processamento e empacotamento em um pipeline automatizável.
> 6. Preservar as quatro IAs escolhidas: UltraSharp V2, PBRify Upscaler V4, PBRify SPAN V4 e RealisticRescaler, respeitando as regras visuais por material já registradas, com saídas opcionais 2x e 4x.
> 7. Aprimorar a classificação baseada em conhecimento dos jogos, documentação, pesquisas autorizadas e correções anteriores.
> 8. Validar o acesso seletivo a arquivos e a criação de pacotes modulares, evitando extrações integrais desnecessárias.
> 9. Validar e ampliar a integração MCP para permitir que Claude Code, Codex e outros agentes utilizem o motor diretamente.
> 10. Criar testes de integração completos sem depender do Studio, com relatórios estruturados e possibilidade de testar etapas individualmente, sem repetir todo o benchmark.
>
> Atualize o roadmap e a documentação, diferenciando funcionalidades implementadas, testes automatizados, testes aprovados na RTX 5070 e testes efetivamente realizados em jogos.
> Não priorize refinamentos visuais do Studio nesta etapa. Corrija apenas os defeitos que comprometam a confiabilidade do motor e de seus resultados.
> Não baixe modelos adicionais, não utilize serviços pagos e não publique releases sem autorização. Ao terminar, forneça os comandos exatos para validar os avanços localmente no Windows.

# Pedido do dono de 02/01/2027: ReverseForge Engine + chaiNNer, mods de textura 2x

> Nova direção do projeto — ReverseForge Engine + chaiNNer
> Vamos iniciar a aplicação prática do motor no nosso projeto de remasterização de texturas, começando por Final Fantasy XII: The Zodiac Age.
> Decidimos utilizar o chaiNNer como processador principal de imagens por IA. O Studio ficará em segundo plano, pois neste momento quero priorizar a produção de mods, não o desenvolvimento da interface gráfica.
> O GPT ficará responsável pela orientação geral, pesquisa de modelos, planejamento e avaliação artística. Você ficará responsável pela implementação técnica, automação, classificação, integração e utilização do motor ReverseForge.
> 1. Ambiente de processamento
> Meu computador possui uma NVIDIA RTX 5070 Blackwell.
> O ambiente já validado está em:
> `C:\ReverseAI\FF12-Lab\gpu-env\Scripts\python.exe`
> Os modelos estão em:
> `C:\ReverseAI\FF12-Lab\models`
> Estou usando o chaiNNer 0.26.1.
> Investigue no código oficial do chaiNNer se podemos reutilizar o Python e as dependências existentes sem comprometer o ReverseForge. Caso não seja seguro, proponha um ambiente separado com o mínimo de instalações e duplicações.
> Não altere nem faça downgrade no ambiente funcional do ReverseForge.
> Investigue também:
>
> * Compatibilidade com Blackwell e CUDA.
> * Utilização dos Tensor Cores pelo PyTorch.
> * FP16, BF16 e TF32, quando suportados pelos modelos.
> * Tile size, consumo de VRAM e desempenho.
> * Possibilidade de utilização futura do chaiNNer em linha de comando.
> * Se existe ganho prático com TensorRT para nossos modelos DAT2, SPAN e ESRGAN.
>
> Não presuma compatibilidade sem evidência. Diferencie o que for validado na sua VM do que depender da minha RTX 5070.
> 2. Organização do projeto
> Crie uma solução simples, utilizando o que já existe no motor, para:
>
> * Inventariar arquivos por metadados.
> * Classificar texturas por categoria de objeto.
> * Classificar texturas por material.
> * Classificar texturas por finalidade do mapa.
> * Agrupar mapas pertencentes ao mesmo material.
> * Identificar duplicações e texturas compartilhadas.
> * Preparar lotes para o chaiNNer.
> * Guardar o modelo e as configurações utilizadas em cada lote.
> * Receber as imagens processadas.
> * Validar dimensões, canais, transparência e formatos.
> * Preparar ZIPs modulares com manifesto e relatório de conflitos.
>
> Não crie uma nova interface gráfica. Priorize CLI, scripts PowerShell e funções existentes do ReverseForge.
> Os caminhos relevantes são:
> Jogo:
> `C:\Program Files (x86)\Steam\steamapps\common\FINAL FANTASY XII THE ZODIAC AGE`
> Vortex:
> `%APPDATA%\Vortex\finalfantasy12\mods`
> Laboratório:
> `C:\ReverseAI\FF12-Lab`
> Motor:
> `C:\ReverseAI\ReverseForge-Lab`
> Não extraia o VBF inteiro. Não modifique a instalação original do jogo. Trabalhe com inventários de metadados e materiais próprios ou autorizados.
> 3. Referências externas
> Investigue a organização, metodologia, formatos e compatibilidade destes projetos:
>
> * PS2 HD Texture Pack For PC:
> https://www.nexusmods.com/finalfantasy12/mods/443
> * The Zodiac Age Remastered:
> https://www.nexusmods.com/finalfantasy12/mods/292
> * FF12 External File Loader:
> https://www.nexusmods.com/finalfantasy12/mods/170
> * FF12specgen:
> https://github.com/Zeneric09/FF12specgen
>
> Utilize-os como referências técnicas e organizacionais. Respeite as permissões dos autores.
> Investigue especialmente as categorias shared, map, chara, high, bg_obj, gadget, treasure, weapon e summon.
> 4. Classificação
> Quero separar as texturas em três dimensões independentes:
> Categoria de objeto:
>
> * Arquitetura.
> * Chão e terreno.
> * Céu e fundos.
> * Vegetação.
> * Objetos.
> * Personagens.
> * NPCs.
> * Monstros.
> * Armas e equipamentos.
> * Tesouros.
> * Texturas compartilhadas.
> * Outros.
>
> Material:
>
> * Pedra.
> * Madeira.
> * Metal.
> * Tecido.
> * Couro.
> * Pele.
> * Cabelo.
> * Vegetação.
> * Vidro.
> * Outros.
>
> Finalidade do mapa:
>
> * Diffuse/albedo.
> * Normal.
> * Specular.
> * Roughness.
> * Ambient occlusion.
> * Height/displacement.
> * Metalness.
> * Opacity/alpha.
> * Emissive.
> * Mapas combinados.
> * Desconhecido.
>
> Não presuma que o FFXII utiliza todos os mapas PBR modernos. Investigue quais existem efetivamente na pipeline gráfica do jogo.
> Quando houver baixa confiança na classificação, marque a textura para revisão manual em vez de classificá-la arbitrariamente.
> 5. Perfis de processamento
> A resolução final do projeto será exclusivamente 2x.
> Modelos principais já selecionados pelo GPT e pelo usuário durante os benchmarks:
>
> * 4x-PBRify_UpscalerV4.
> * 4x-UltraSharpV2.
> * 4x-PBRify_UpscalerSPANV4.
> * 4x-RealisticRescaler.
>
> Os modelos são nativamente 4x. Podemos executar a IA e reduzir sua saída para 2x com um filtro adequado de redução.
> Não utilizar Lanczos como método de upscale ou substituto automático das IAs.
> Preferências já validadas visualmente:
>
> * Pedra: PBRify V4, seguido pelo UltraSharp V2.
> * Madeira: PBRify V4, seguido pelo UltraSharp V2.
> * Tecido: UltraSharp V2.
> * Metal: PBRify V4, seguido pelo UltraSharp V2.
> * Metal com detalhes criativos adicionais: RealisticRescaler.
> * SPAN V4: alternativa rápida ou seletiva.
>
> Não precisamos repetir os benchmarks de seleção dessas quatro IAs.
> Mapas normais não devem passar automaticamente por modelos de cor. Preservar os originais como padrão quando forem adequados. Mapas técnicos e transparência devem receber tratamento separado.
> 6. Integração com o chaiNNer
> Investigue o formato real dos arquivos de chain da versão instalada e a possibilidade de criar templates válidos.
> Quero inicialmente cinco templates simples:
>
> 1. Albedo/diffuse 2x.
> 2. Texturas RGBA com tratamento separado de alpha.
> 3. Normal maps.
> 4. Mapas escalares.
> 5. Personagens.
>
> Não invente IDs de nodes nem formatos de arquivos. Verifique no código oficial.
> Se for possível automatizar a criação das chains com segurança, implemente. Caso contrário, documente exatamente as conexões e configurações para montarmos manualmente.
> 7. Armazenamento e empacotamento
> Economizar espaço em disco é prioridade.
>
> * Não duplicar os modelos existentes.
> * Não duplicar o jogo inteiro.
> * Não criar grandes benchmarks novamente.
> * Processar um lote de cada vez.
> * Reutilizar arquivos temporários quando possível.
> * Implementar limpeza seletiva apenas de temporários produzidos pela própria pipeline.
> * Não apagar arquivos existentes ou resultados aprovados automaticamente.
>
> Os ZIPs finais precisam ser modulares e possuir caminhos internos compatíveis com o External File Loader e Vortex.
> Detectar conflitos entre pacotes e evitar que a ordem de instalação seja relevante quando não houver dependências reais.
> Validar os formatos DDS, mipmaps, transparência e eventuais contêineres específicos.
> 8. Primeira entrega
> Nesta primeira etapa, não quero processar o jogo inteiro.
> Quero receber:
>
> 1. Diagnóstico do ambiente chaiNNer e RTX 5070.
> 2. Inventário das funcionalidades existentes do motor que podemos reutilizar.
> 3. Implementação mínima da integração de inventário, classificação e preparação de lotes.
> 4. Um exemplo funcional utilizando pequenas texturas sintéticas ou autorizadas.
> 5. Templates de chain, se tecnicamente viável.
> 6. Comandos PowerShell completos para executar os testes no meu computador.
> 7. Relatório dos problemas, limitações e pendências.
> 8. Atualização do roadmap, DIRETRIZES.md, STATUS.md e TESTES_REAIS.md.
>
> Preserve o trabalho anterior. Não volte a investir tempo em telas ou funcionalidades cosméticas do Studio.
> Trabalhe na branch atual, com commits organizados, testes e documentação. Não faça merge na main nem publique releases nesta etapa.
> Nosso objetivo é chegar rapidamente a uma pipeline prática de produção de mods de textura 2x, usando o ReverseForge como auxiliar e o chaiNNer como processador principal.
>
> Complementando o pedido anterior:
> Considere concluída a investigação inicial das dependências do chaiNNer. Vou instalar somente o PyTorch no Python Integrated, mantendo o ambiente do ReverseForge separado.
> Aceito sua proposta de implementar FP16 e BF16 no motor, considerando a compatibilidade individual dos quatro modelos principais e minha RTX 5070 Blackwell.
> Implemente as seguintes condições:
>
> * FP32 permanece disponível e como referência de qualidade.
> * FP16 e BF16 devem ser opções explícitas.
> * Não realizar fallback silencioso de precisão ou modelo.
> * Registrar a precisão realmente utilizada.
> * Criar um teste curto que compare tempo, VRAM, estabilidade e diferenças de imagem em relação ao FP32.
> * Verificar valores inválidos, NaN, alterações de cor e artefatos.
> * Não tornar precisão reduzida padrão antes da validação na minha GPU.
>
> Investigue também se o chaiNNer 0.26.1 oferece as mesmas opções de precisão ou se existem limitações específicas na implementação dele.
> Não quero, contudo, que essa otimização se transforme em uma nova etapa extensa de desenvolvimento. Após a implementação mínima, priorize a integração ReverseForge + chaiNNer solicitada anteriormente, especialmente o inventário, a classificação, a preparação de lotes e o recebimento das texturas processadas para empacotamento.
> A parte mais importante agora é conseguir produzir mods de textura reais, sem depender do Studio.

# Pedido do dono de 02/01/2027: TensorRT desde o início

> Decidimos utilizar TensorRT desde o início da produção definitiva das texturas.
> O changelog oficial do chaiNNer 0.26.0 confirma suporte nativo à conversão e inferência TensorRT, inclusive BF16.
> Vou instalar ONNX e TensorRT pelo Dependency Manager.
> Acrescente à integração em desenvolvimento:
>
> * Suporte aos templates TensorRT do chaiNNer.
> * Conversão dos quatro modelos principais para engines reutilizáveis.
> * BF16 para os modelos DAT2, quando compatível.
> * FP16 para SPAN e ESRGAN, quando compatível.
> * Configuração de tiles e dimensões adequada à RTX 5070.
> * Registro das configurações e reutilização das engines entre lotes.
> * Preservação dos modelos originais.
> * Validação de qualidade e desempenho.
> * Identificação explícita de modelos não convertíveis.
>
> Não precisamos repetir os benchmarks de seleção artística das IAs. Precisamos apenas validar a aceleração e preparar o fluxo definitivo de produção 2x.
> Priorize a integração com a implementação atual, sem criar novas interfaces ou aumentar desnecessariamente o escopo do projeto.

# Pedido do dono de 02/01/2027: a primeira engine da RTX 5070 e a sequência inteira

> A primeira compilação real do TensorRT na minha RTX 5070 foi bem-sucedida.
> Engine: C:\ReverseAI\FF12-Lab\models\TensorRT\4x-PBRify_UpscalerV4_BF16_RTX5070_256.engine
> Configuração: PBRify Upscaler V4, ONNX FP32 opset 14, TensorRT BF16, resolução fixa 256x256, workspace 4 GB, Blackwell SM 120.
> Compilação: aproximadamente 18 minutos e 31 segundos. Arquivo final: 81,1 MiB.
> O TensorRT emitiu avisos de clipping de constantes durante a conversão BF16, mas finalizou a compilação.
> Acrescente à integração existente:
>
> * Importação e registro de engines TensorRT previamente compiladas pelo usuário.
> * Validação de compatibilidade e comparação com o modelo original em FP32 antes de aprovar a engine importada.
> * Reutilização das engines aprovadas sem recompilação desnecessária.
> * Validação de tiles, bordas e emendas.
> * Automação local das etapas inventory, prepare, run, take e clean, com possibilidade de executar uma sequência inteira pelo PowerShell.
> * Registro do progresso, tempo, erros e arquivos faltantes.
> * Limpeza controlada dos temporários, sem duplicar modelos ou apagar originais.
>
> Mantenha a possibilidade de abrir e ajustar as chains manualmente no chaiNNer.
> O processamento definitivo será realizado localmente na minha RTX 5070. Sua VM deve servir para desenvolvimento e validação da automação, não para processar as texturas do jogo.
> Não desenvolva novas telas do Studio. Priorize a produção do primeiro lote de texturas 2x do FFXII. Atualize a documentação e o roadmap, distinguindo implementação, teste automatizado e validação efetiva na minha GPU.

# Resultado do dono de 02/01/2027: TensorRT não é obrigatório

> Novo resultado real na RTX 5070:
> PBRify Upscaler V4, entrada RGB 256x256, upscale nativo 4x seguido de redução Area (Box) para 2x:
>
> * TensorRT BF16, tile 256: 11 segundos em duas execuções.
> * PyTorch, tile automático: aproximadamente 1 segundo.
> * PyTorch, tile 256: aproximadamente 1 segundo.
>
> As imagens são visualmente muito semelhantes. A equivalência numérica e a precisão efetivamente utilizada ainda precisam ser verificadas.
> Portanto, não torne TensorRT obrigatório. Mantenha ambos os backends e permita escolher o mais eficiente por modelo.
> Na validação automatizada, separe carregamento, inicialização, inferência e salvamento. Compare também o desempenho em lote, com aquecimento da GPU, mesmas imagens, mesmos tiles e mesma redução final.
> Reutilize a engine já compilada. Não repita benchmarks de seleção artística dos modelos nem crie arquivos temporários desnecessários.
> Registre esse resultado na documentação e continue priorizando a automação da produção de texturas 2x do FFXII.

# Pedido do dono de 02/01/2027: sufixos antes dos hashes

> Encontramos um bug concreto no primeiro inventário real do FFXII.
> O ReverseForge inventariou 33.792 texturas DDS.PHYRE. Analisei o CSV gerado e encontrei:
>
> * 9.529 texturas em shared/map, todas classificadas como Diffuse/albedo.
> * Dessas, 3.036 possuem o sufixo _n antes dos hashes.
> * Outras 3.000 possuem o sufixo _spec antes dos hashes.
> * Ambas as categorias foram incorretamente classificadas como albedo.
> * 32.310 das 33.792 texturas estão com material marcado como Revisar.
>
> Exemplos do padrão:
>
> * aircon_00_[hash][hash][hex].dds
> * aircon_00_n_[hash][hash][hex].dds
> * aircon_00_spec_[hash][hash][hex].dds
>
> Corrija o reconhecimento dos sufixos anteriores aos hashes especificamente no perfil FFXII, preservando o nome e caminho originais.
> Agrupe os mapas correspondentes por material. Use evidências dos canais e dos pixels quando disponíveis, sem presumir que specular seja roughness ou que todo arquivo sem sufixo seja albedo.
> Adicione testes de regressão para esse padrão e garanta que mapas incertos não recebam automaticamente IA de cor.
> Não é necessário identificar visualmente todos os 33 mil materiais agora. Priorize a classificação segura dos tipos de mapa e a preparação de um primeiro lote pequeno com materiais conhecidos.
> Não expanda o escopo, não implemente novas interfaces e não repita benchmarks antigos. Atualize o roadmap com esse defeito descoberto em dados reais e entregue os próximos passos para produção.

# Pedido do dono de 02/01/2027: auditoria do reconhecimento de texturas

> Antes de continuar, precisamos investigar uma falha grave na cobertura do reconhecimento de texturas reais do FFXII.
> Investimos vários dias desenvolvendo e aprimorando a classificação, reconhecimento de materiais, análise de pixels, agrupamento e perfis de jogos. Entretanto, o primeiro inventário real apresentou:
>
> * 33.792 texturas inventariadas.
> * 32.310 materiais marcados como Revisar.
> * Apenas 4,39% de cobertura de classificação de materiais.
> * 21.788 mapas classificados como albedo.
> * 6.180 como normal.
> * 5.823 como specular.
> * 1 desconhecido.
> * 9.529 texturas compartilhadas classificadas como albedo, incluindo 3.036 com sufixo _n e 3.000 com sufixo _spec antes dos hashes.
>
> Não quero uma simples correção pontual que esconda o problema maior.
>
> 1. Audite todo o código de reconhecimento de texturas desenvolvido até hoje.
> 2. Verifique se o comando chainner inventory utiliza efetivamente o classificador completo ou apenas heurísticas simplificadas.
> 3. Identifique funcionalidades de reconhecimento existentes que não estão sendo aproveitadas nesse fluxo.
> 4. Investigue se os pixels das texturas estão realmente sendo analisados ou se a classificação utiliza somente nomes e caminhos.
> 5. Compare o reconhecimento utilizado pelo Studio, pelo motor e pela integração com chaiNNer.
> 6. Corrija a interpretação dos nomes reais do FFXII, incluindo hashes, sufixos e agrupamento de mapas.
> 7. Reutilize o código existente. Não crie outro classificador paralelo sem justificativa técnica.
> 8. Separe métricas de cobertura, precisão, confiança e classificações desconhecidas. Não aumente artificialmente a cobertura inventando classificações.
> 9. Investigue métodos de reconhecimento visual e semântico que possam complementar as heurísticas existentes.
> 10. Prepare uma amostra representativa de texturas reais para validação manual e automatizada.
> 11. Transforme os padrões encontrados no inventário real em testes permanentes de regressão.
> 12. Garanta que mapas incertos nunca recebam automaticamente um processamento potencialmente destrutivo.
>
> Preserve todo o trabalho anterior de GPU, PyTorch, TensorRT, chaiNNer, DDS e automação.
> Quero entender a causa raiz dessa baixa cobertura antes de avançarmos para o processamento em massa. Apresente evidências do código, o que foi efetivamente reaproveitado, o que estava desconectado e o que precisa ser corrigido.
> Não considere testes sintéticos suficientes para declarar o reconhecimento pronto. Nosso objetivo é produzir texture packs de jogos reais, não apenas passar testes automatizados.

# Pedido do dono de 02/01/2027: reconhecimento visual híbrido
Texto integral:

> Li integralmente a auditoria RECONHECIMENTO.md. Concordo com a correção estrutural e com a necessidade de medir a precisão, mas não quero que o reconhecimento visual complementar fique apenas como pesquisa ou recomendação futura.
>
> Continue o desenvolvimento do motor enquanto estou longe do computador.
>
> Implemente uma arquitetura híbrida e modular de reconhecimento visual de texturas, reaproveitando integralmente as funcionalidades existentes.
>
> Prioridades:
>
> 1. Audite e aproveite a integração existente do SigLIP 2, verificando se ela está efetivamente conectada ao classificador unificado e aos fluxos automatizados.
> 2. Implemente um provedor DINOv2 para extração de características, similaridade visual, agrupamento de texturas e classificação por exemplos.
> 3. Avalie e implemente DINOv3 como provedor opcional, respeitando sua licença e verificando se oferece benefícios concretos.
> 4. Implemente um adaptador opcional para Qwen3-VL 4B e 8B, destinado principalmente aos casos desconhecidos, ambíguos ou conflitantes.
> 5. Combine evidências estruturais da engine, nomes, modelos 3D, análise técnica dos pixels, reconhecimento visual e conhecimento aprendido.
> 6. Implemente reconhecimento hierárquico de categoria, material, submaterial e tipo de mapa, mantendo essas dimensões independentes.
> 7. Implemente agrupamento por similaridade, armazenamento persistente dos embeddings, deduplicação e reaproveitamento das classificações.
> 8. Desenvolva aprendizado por exemplos e propagação controlada de rótulos, evitando que eu precise classificar milhares de texturas manualmente.
> 9. Separe os conjuntos de aprendizado, calibração e avaliação para evitar resultados artificialmente inflados.
> 10. Implemente processamento em lote, retomada após interrupção, cache, registro de desempenho e gerenciamento de VRAM.
> 11. Utilize uma estratégia de escalonamento: métodos baratos primeiro e modelos mais sofisticados somente quando necessários.
> 12. Integre os recursos ao motor, CLI, API, MCP e pipeline existente, sem desenvolver novas telas do Studio neste momento.
> 13. Prepare a execução local na minha RTX 5070, com instalação opcional dos modelos e verificação de dependências.
> 14. Realize testes automatizados e benchmarks com conjuntos públicos de texturas devidamente licenciados, sem depender inicialmente do meu FFXII.
> 15. Preserve os mapas técnicos e os arquivos originais. Nenhuma IA visual deve sobrescrever evidências estruturais confiáveis sem registrar o conflito.
> 16. Documente licenças, limitações, precisão, cobertura, desempenho, consumo de memória e evidências reais.
>
> Não abandone funcionalidades anteriores, não duplique classificadores e não transforme desconhecidos em respostas aparentemente corretas.
>
> O objetivo não é simplesmente adicionar modelos de IA, mas construir um sistema de reconhecimento visual integrado, reutilizável, progressivamente mais inteligente e aplicável a diferentes jogos e engines.
>
> Não espere minha disponibilidade para avançar nas tarefas que podem ser desenvolvidas na VM. Quando eu retornar ao PC, quero validar o sistema integrado com as 33.792 texturas reais do FFXII.
>
> Atualize o roadmap, publique os commits na branch atual e diferencie claramente implementação, testes automatizados, benchmarks públicos e validação real na minha GPU.
>
> Complemento após ler seu relatório final:
>
> Preserve integralmente as correções recém-implementadas, os 2.404 testes aprovados, o classificador unificado, as evidências da PhyreEngine e a integração com o chaiNNer.
>
> Concordo que precisamos medir a precisão com uma amostra rotulada do FFXII, mas isso não deve impedir o desenvolvimento dos provedores visuais enquanto estou longe do computador.
>
> Priorize o DINOv2 como primeiro candidato complementar ao SigLIP 2. Avalie DINOv3 e Qwen3-VL mediante benefícios mensuráveis, compatibilidade, licença e consumo de recursos. Não torne todos os modelos obrigatórios.
>
> Quero também minimizar o trabalho manual de rotulagem. Desenvolva mecanismos de agrupamento visual, seleção de amostras representativas, aprendizado por exemplos e propagação controlada das minhas correções. Mantenha uma amostra independente para medir a precisão real.
>
> Garanta que o reconhecimento visual esteja efetivamente integrado ao inventário, ao classificador unificado e ao pipeline de produção, para não repetirmos o problema de funcionalidades desenvolvidas e posteriormente ignoradas pelo fluxo principal.
>
> Não inicie produção em massa nem declare a precisão validada antes dos testes reais no meu computador.
>
> Continue autonomamente com tudo que puder desenvolver e testar na VM. Quando eu retornar ao PC, quero executar uma sequência consolidada de validação, preferencialmente automatizada pelo PowerShell, sem precisar repetir dezenas de procedimentos manuais.

**Decisão do dono no mesmo dia, sobre o DINOv3:**

> Eu aceito os termos do dinov3, execute o comando.

# Pedido do dono de 02/01/2027: da validação ao primeiro lote real
Texto integral:

> Já estou disponível para iniciar os testes reais no meu computador com a RTX 5070.
>
> Leia também o novo plano de produção e modernização gráfica que o GPT publicou:
>
> https://github.com/reverseai001/reverseforge-ai/pull/80
>
> Esse documento norteará nosso trabalho no FFXII e futuramente em outras engines.
>
> Enquanto realizo a etapa 6w de validação do reconhecimento, prepare a transição para o primeiro lote real de produção 2x, revisando a integração entre o classificador visual, a memória de reconhecimento, os quatro modelos de upscale escolhidos e o chaiNNer.
>
> Confirme que as classificações aprendidas durante a validação serão aproveitadas na produção, sem repetir análises ou perder o conhecimento acumulado.
>
> Prepare os comandos exatos para o primeiro lote pequeno, os critérios de aprovação e o procedimento de correção pontual de resultados defeituosos.
>
> Não repita benchmarks já concluídos, não inicie novas pesquisas longas e não comece ainda as etapas de modernização da iluminação.
>
> Nossa prioridade agora é validar, produzir e obter o primeiro pacote funcional.
>
> Aguarde meus resultados reais antes de alterar novamente o classificador.


# Pedido do dono de 02/01/2027: otimizar o reconhecimento na RTX 5070, sem mexer no classificador
Texto integral:

> A etapa 6w já está rodando no meu computador, com DINOv2 e DINOv3 instalados, 2.099 modelos lidos e 33.792 texturas encontradas.
> Quero que investigue a otimização do reconhecimento visual para minha RTX 5070 Blackwell de 12 GB.
> Verifique:
>
> * Se DINOv2, DINOv3 e SigLIP 2 estão efetivamente utilizando CUDA e Tensor Cores.
> * Inferência em BF16 e FP16, comparada com FP32.
> * Processamento em batches adaptativos de 8, 16, 32 e 64 imagens, respeitando a VRAM disponível.
> * Exportação ONNX e compatibilidade com TensorRT.
> * ONNX Runtime CUDA como alternativa.
> * Paralelização da leitura, descompressão e preparação das texturas.
> * Reutilização dos embeddings e deduplicação por conteúdo.
> * Carregamento dos modelos uma única vez por sessão.
> * Separação das métricas de leitura, decodificação, pré-processamento e inferência.
>
> Prepare um benchmark reproduzível para minha GPU, medindo texturas por segundo, VRAM, tempo de inicialização e impacto na precisão do reconhecimento.
> Não torne TensorRT obrigatório. Se PyTorch for mais eficiente, mantenha-o como padrão.
> Não altere o classificador nem invalide os caches da etapa 6w que estou executando. Desenvolva as otimizações separadamente, preservando a compatibilidade com outros jogos e engines.
> Não considere testes simulados na VM como comprovação de desempenho na RTX 5070.

**No mesmo dia, com os resultados da primeira rodada (vale sobre o pedido acima no que toca a TensorRT):**

> Primeira rodada da etapa 6w concluída com sucesso no FFXII real.
> Resultados:
>
> * 2.099 modelos lidos.
> * 33.792 texturas analisadas na etapa de pixels.
> * DINOv2 Small: 9.128 imagens, 1.206,8 imagens/s, batch 128, pico de 366 MB de VRAM.
> * DINOv3 Small: 9.128 imagens, 1.289,2 imagens/s, batch 128, pico de 298 MB de VRAM.
> * Ambos reportaram execução na NVIDIA RTX 5070.
> * PyTorch 2.9.1+cu128, CUDA True.
> * 60 imagens representam 3.721 das 10.018 texturas sem resposta.
>
> A suspeita anterior de execução pela CPU não se confirmou. Registre esses benchmarks reais na documentação.
> Não priorize TensorRT para o reconhecimento visual neste momento, pois a inferência já está muito rápida. Investigue separadamente os tempos de leitura, decodificação, preparação, inferência e armazenamento.
> Preserve os caches e resultados. Vamos agora rotular as amostras, medir a precisão e ensinar o classificador antes da produção do primeiro lote real.

**Auditoria dos rótulos, depois da primeira rodada:**

> Realize uma segunda classificação visual independente das 253 texturas. Compare posteriormente com os rótulos produzidos pelo ChatGPT, identifique divergências e justifique as correções. Preserve a separação entre aprendizado e avaliação. Não altere o classificador nem inicie o treinamento até concluirmos essa auditoria.
