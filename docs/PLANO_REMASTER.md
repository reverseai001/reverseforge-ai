# Plano de produção e modernização gráfica — ReverseAI / ReverseForge AI

**Data:** 02/01/2027 · **Revisão:** 1.0 · **Natureza:** plano de trabalho, não relatório de funcionalidades concluídas.

## 1. Objetivo e decisão de prioridade

O primeiro projeto de referência é **Final Fantasy XII: The Zodiac Age (PC/Steam, PhyreEngine, DirectX 11)**. O objetivo é alcançar uma modernização gráfica incremental, funcional, reversível, fiel à direção artística e utilizável durante uma partida completa. O ReverseForge deve servir como infraestrutura reutilizável de pesquisa, classificação, orquestração, testes e empacotamento; o projeto não se resume ao FFXII.

**Ordem de execução:** classificador suficiente e seguro → primeiros resultados reais → lotes de produção 2x → pacote modular funcional, correções pontuais e validação → materiais, sombras, iluminação, atmosfera, reflexos e pós-processamento → integração e estabilização → transferência do método para outros jogos.

Não esperar perfeição do classificador para começar a produção dos itens já comprovados. Não saltar para novas tecnologias enquanto o primeiro fluxo ainda não estiver funcionando de ponta a ponta. Não fazer novo Studio, motor de upscale ou infraestrutura paralela quando a existente atende.

**Fora do escopo atual:** ray tracing por hardware, path tracing, DLSS Ray Reconstruction (RR), RTX Remix e substituição integral do renderizador. Não são critérios de sucesso, dependências nem tarefas de desenvolvimento agora. Reavaliar somente por decisão posterior do proprietário e com evidência nova. Modernizar a aparência não exige recriar o jogo, seus níveis, personagens ou ativos proprietários.

Este plano complementa [VISION.md](VISION.md), [DIRETRIZES.md](DIRETRIZES.md), [HANDOFF.md](HANDOFF.md), [ROADMAP.md](ROADMAP.md) e a [issue #78](https://github.com/reverseai001/reverseforge-ai/issues/78). Não substitui diretrizes anteriores, não altera prioridades de outros trabalhos aprovados e não autoriza merge na main, publicação de releases, gastos, nem operações destrutivas. O roadmap operacional continua sendo `docs/roadmap.json`; não editar o Markdown gerado manualmente.

## 2. Ponto de partida e evidências

| Item | Evidência / limite atual |
| --- | --- |
| Inventário FFXII | Primeiro VBF: 89.415 entradas e 33.792 texturas DDS.PHYRE, conforme registros anteriores. Revalidar após correções; entradas não equivalem a texturas únicas. |
| Classificador | [RECONHECIMENTO.md](RECONHECIMENTO.md) registra que o inventário antigo usava só nomes, ignorava parte das provas e confundia sufixos antes de hashes. O alto percentual de materiais desconhecidos não era uma taxa de erro medida. A precisão no pacote real continua pendente de amostra rotulada. |
| Fluxo de produção | [CHAINNER.md](CHAINNER.md), [TEXTURE_PACKS.md](TEXTURE_PACKS.md) e [TESTES_REAIS.md](TESTES_REAIS.md): integração, testes automatizados e etapas locais documentadas; lote completo do FFXII e validação no jogo ainda não aprovados. |
| GPU | RTX 5070, 12 GB. Engine TensorRT PBRify V4 BF16 fixa 256 compilada pelo dono; teste isolado relatado ~11 s versus ~1 s em PyTorch. Não generalizar para batches nem afirmar precisão BF16 interna sem inspeção. |
| Seleção artística | Preferências já registradas: PBRify V4, PBRify SPAN V4, RealisticRescaler e UltraSharp V2. Preservar as regras do perfil aprovado; não repetir a seleção completa sem motivo. |
| Jogo | Substituições externas já foram observadas pelo proprietário; isso não valida todo o pacote reconstruído, todos os tipos de recurso ou toda a campanha. |

Antes de executar, conferir o checkpoint mais novo, a edição/build instalada, ferramentas, hashes e estado real do código. Separar resultado reportado pelo dono, teste automatizado, hipótese e validação visual no jogo.

## 3. Fase A — classificador em camadas (prioridade imediata)

### A1. Inventário e três eixos independentes

Manter um único classificador e um registro por recurso/versão, com caminho, identidade, hash, tamanho, formato, compressão, mipmaps, canais, transparência, referências, evidência e confiança. Separar:

- **Tipo de mapa:** cor/albedo/diffuse, normal, specular, roughness, metallic, AO, emissive, height, máscara, mapa combinado, UI/fontes e desconhecido. Alpha pode carregar dados, não apenas transparência.
- **Material visual:** pedra, madeira, metal, couro, tecido, pele, vegetação, água, vidro, terra, areia, etc.; aceitar misturas e desconhecido.
- **Contexto/objeto:** personagem, NPC, equipamento, ambiente, terreno, arquitetura, vegetação, partículas, interface, fontes, outros.

O tipo de mapa é uma decisão de segurança; o material orienta a seleção artística. Falhar no material não impede toda textura de cor já comprovada de passar por um perfil conservador aprovado. Nenhuma textura de tipo incerto recebe automaticamente modelo de cor.

### A2. Hierarquia de evidências e IA

| Camada | Função | Salvaguarda |
| --- | --- | --- |
| 0 — estrutura | Cabeçalhos, formato, dimensões, canais e metadados | Não interpretar compressão ou canal isolado como prova universal. |
| 1 — engine | Referências de modelos/materiais, slots, tabelas, famílias de mapas, relações de uso | Prioridade à evidência semântica verificada. Hash no nome só é removido para análise, nunca do identificador real. |
| 2 — regras e pixels | Nomes, sufixos, grupos, estatísticas de canais, alpha, vetores, padrões, máscaras | Concordância ou conflito explícito; não transformar ausência de sufixo em albedo. |
| 3 — memória | Correções anteriores, exemplos rotulados, vizinhos, embeddings e grupos confirmados | Proveniência; propagação limitada por identidade/relação e confiança; nunca generalizar uma pasta inteira sem prova. |
| 4 — IA visual | SigLIP 2 como sugestão já disponível; DINOv2 Base com exemplos rotulados como primeiro piloto; DINOv3 como comparação opcional | Medir ganho contra as camadas anteriores, licenças/versões e VRAM; sem obrigar novos modelos. |
| 5 — escalonamento | VLM local (ex.: Qwen3-VL 4B/8B, quantização quando compatível) nos casos úteis e ambíguos | Não rodar indiscriminadamente em 33 mil imagens; respostas são sugestões, não autoridade sobre canais. |
| 6 — revisão humana | Amostras cegas, conflitos, erros críticos e aprovações pontuais | Rótulos versionados e correções reutilizáveis; deixar desconhecido se não houver evidência. |

Usar modelos opcionais, cache de embeddings por hash/modelo/versão/preprocessamento, processamento incremental e descarregamento da GPU entre tarefas pesadas. Não baixar pesos, instalar dependências ou acessar serviços pagos sem as permissões aplicáveis. Testar primeiro com imagens originais de teste ou recursos autorizados; nada de ativos protegidos no Git.

### A3. Critério para liberar produção

- [ ] Um inventário revisado, com cobertura, confiança, desconhecidos, fonte e conflitos separados por eixo.
- [ ] Amostra de referência rotulada com classes raras e famílias compartilhadas; dividir treino/referência, calibração e teste por grupos para evitar vazamento. Uma amostra de aproximadamente 200 itens é um ponto inicial sugerido, não garantia de precisão.
- [ ] Medir matriz de confusão, precisão por classe, cobertura/abstenção, revisão manual, erros críticos, tempo e VRAM. Comparar ablações das camadas de IA; desconhecido não é erro automaticamente.
- [ ] Na amostra de validação, nenhum caso conhecido de normal/máscara/specular/etc. encaminhado incorretamente a um modelo de cor. Se surgir um, bloquear aquela regra, corrigir e repetir a avaliação pertinente.
- [ ] Perfil de produção validado para as classes confiáveis; itens incertos preservados e registrados. Limiares de confiança definidos por evidência e aprovação do dono, não por percentuais inventados.

**Decisão:** liberar lote piloto por classe confirmada mesmo que outras classes ainda estejam em revisão. Não exigir 100% dos materiais conhecidos nem prolongar pesquisa de reconhecimento sem benefício medido.

## 4. Fase B — primeiros resultados e fluxo local 2x

- [ ] Usar amostras autorizadas e originais de referência, incluindo cor RGB, RGBA/recortes, texturas pequenas/grandes, retangulares, repetíveis e mapas técnicos.
- [ ] Preparar rota de ponta a ponta com o motor/CLI + chaiNNer: inventário → preparação → execução → retorno dos resultados → conferência → empacotamento de teste → instalação/reversão autorizada.
- [ ] Usar os perfis e modelos previamente aprovados para tratamentos permitidos; quando um modelo nativo 4x for escolhido para saída 2x, registrar interpolação e redução (ex.: Area/Box), sem prometer ganho de fidelidade sem inspeção.
- [ ] Para mapas técnicos, não aplicar modelos artísticos cegamente. Preservar sem alteração quando não houver tratamento autorizado e validado. Conferir espaço de cor, canais empacotados, orientação de normal, renormalização quando aplicável, alpha, bordas, costuras e mipmaps.
- [ ] Comparar PyTorch e TensorRT no mesmo conjunto, tile, escala e configuração de qualidade, caso exista dúvida operacional. Separar carga, inicialização, warm-up, inferência, escrita, falhas, tempo completo por lote, VRAM e qualidade. Evitar recompilação da engine já disponível; manter PyTorch como alternativa e escolher backend por resultado real.
- [ ] Verificar formato, dimensões, identidade dos caminhos, hashes e rollback em ambiente autorizado. Testar com o usuário na RTX 5070; cloud/CI não substitui teste GPU e visual real.

**Saída:** pequeno piloto representativo, recibo, comparação antes/depois e decisão GO/NO-GO por perfil. Um resultado defeituoso não invalida automaticamente todos os perfis.

## 5. Fase C — produção em lotes e correções pontuais

A escala pretendida inicialmente é 2x, não 4x universal. O objetivo é uma produção sustentável, sem multiplicar arquivos temporários ou gastos de armazenamento.

1. Separar lotes por perfil de tratamento, contexto e compatibilidade; manter relação de recursos compartilhados e mapas irmãos. Deduplicar por identidade comprovada, não por semelhança visual apenas.
2. Executar primeiro um lote pequeno, depois um intermediário e ampliar progressivamente. Tamanhos sugeridos para calibrar: dezenas, centenas e posteriormente milhares, adaptados à memória e às falhas.
3. Processar em fila com checkpoints, retomada, timeout por item/lote, limite de VRAM/RAM/disco e manifesto de entradas/saídas. Não reprocessar o que já foi aprovado com a mesma configuração.
4. Isolar falhas: corrigir a classificação, a receita, o tile ou o codec específico; reexecutar apenas itens afetados. Quando a causa for sistêmica, invalidar a política/cache correspondente e refazer os grupos impactados.
5. Detectar automaticamente arquivos ausentes, formatos inválidos, dimensões erradas, valores suspeitos, canais alterados, mipmaps e transparência defeituosos. Revisar amostras aleatórias, extremos e todos os alertas. Métricas de imagem não substituem avaliação artística.
6. Manter os originais intocados e limpar somente temporários listados, autorizados e dispensáveis após conferência. Não armazenar material protegido em repositório, CI ou relatórios públicos.

**Aceitação:** todos os itens contabilizados como aprovados, preservados, ignorados justificadamente ou falhos; nada sumido silenciosamente. Checkpoint reproduzível de cada lote; correção individual sem refazer o projeto inteiro.

## 6. Fase D — primeiro pacote funcional e validação

- [ ] Empacotar alterações originais/autorizadas em componentes modulares, com manifesto, versão do jogo, dependências, conflitos, instruções, hashes e reversão; não distribuir arquivos proprietários do jogo ou de terceiros sem permissão.
- [ ] Preferir o carregamento externo compatível e reversível a substituir permanentemente o VBF. Comprovar a versão do loader, a estrutura e a precedência de arquivos. Reempacotar somente quando necessário e comprovado.
- [ ] Testar separadamente uma área representativa, áreas externas/internas, personagens, interface, transparências, combate, menus, transições, cutscenes e diferentes condições de câmera. Registrar cenas e saves localmente, sem divulgar conteúdo protegido.
- [ ] Comparar frame time (mediana e p95/p99), FPS, VRAM, RAM, carregamento e estabilidade na mesma resolução/condições. Meta inicial sugerida: 1440p/60 FPS (16,7 ms por quadro), ajustável após baseline real.
- [ ] Validar instalação, desativação, reinstalação, conflitos e recuperação. Confirmar com o proprietário a entrega local. Release pública é uma decisão separada.

**Marco M1:** pacote 2x utilizável, reversível, com cobertura declarada e problemas conhecidos. Melhorias gráficas adicionais podem ser pesquisadas em paralelo sem deslocar a produção, mas passam a ser a prioridade de implementação somente após a aprovação de M1.

## 7. Fase E — pesquisa e reaproveitamento para modernização além de texturas

Pesquisar antes de implementar. Usar o [ModScout](MOD_SCOUT.md), as ferramentas já existentes e a memória cumulativa. Para cada candidato, registrar versão/commit, fonte, estado de manutenção, requisitos, licença/permissões, dependências, incompatibilidades, ganhos esperados, riscos e prova de teste. Compatibilidade declarada, inferida e comprovada são diferentes.

Candidatos iniciais, identificados em pesquisa pública em 02/01/2027 (referências, não dependências obrigatórias):

| Fonte | O que interessa | Decisão inicial |
| --- | --- | --- |
| [Luminaire — PBR and Lighting Overhaul](https://www.nexusmods.com/finalfantasy12/mods/554) | Iluminação local e materiais; histórico e problemas relatados | Investigar método e compatibilidade; descrição principal não verificada integralmente, não presumir licença nem copiar arquivos. |
| [Shadow of Ivalice](https://www.nexusmods.com/finalfantasy12/mods/458) | Sombras nativas e limites do atlas de cascatas | Referência técnica; autor exige autorização para modificações/uso de seus arquivos. Avaliar solução independente ou dependência autorizada. |
| [Aurora of Ivalice](https://github.com/FelipeJulio/AuroraOfIvalice) | Transição gradual para pôr do sol, perfis por mapa e persistência | Avaliar fonte e licença antes de reutilizar; não é prova de ciclo físico completo dia/noite. |
| [FF12 External File Loader](https://www.nexusmods.com/finalfantasy12/mods/170) | Carregamento externo, módulos e reversão | Candidato a dependência, versão e compatibilidade precisam ser verificadas. |
| [ReShade](https://reshade.me/) e [REST Enhanced](https://github.com/Moshi-Shian/ReshadeEffectShaderToggler) | Pós-processamento, profundidade e colocação de efeitos antes da interface/fog | Provar buffers e estabilidade; não acumular injetores incompatíveis. |
| [iMMERSE](https://github.com/martymcmodding/iMMERSE) e [qUINT](https://github.com/martymcmodding/qUINT) | AO, anti-aliasing, bloom, DOF, deband e SSR | Avaliar efeitos individualmente e suas permissões; sem obrigar compra. |
| [3Dmigoto](https://github.com/bo3b/3Dmigoto) | Modificação de shaders DX11, para estudos autorizados | Candidato experimental; preferir API/loader documentado e efeitos originais. |

O próprio jogo é referência de estilo e compatibilidade; não reconstruir seus ativos distintivos nem incorporar código/shaders proprietários. Reaproveitar conhecimento técnico e ferramentas permitidas, usar dependências separadas quando apropriado, obter autorização antes de reutilizar conteúdo de terceiros, criar implementações originais quando necessário. Não baixar automaticamente arquivos executáveis ou de procedência desconhecida.

## 8. Fase F — modernização gráfica em módulos

Ordem sugerida abaixo, ajustável por evidência e por dependências. Cada módulo é opcional, tem controle de intensidade/desativação, baseline, teste isolado e teste integrado.

| Módulo | Objetivo prático | Primeira abordagem, limites e aceite |
| --- | --- | --- |
| F1 — sombras | Sombras de contato e projeções mais estáveis, suaves e definidas | Ajustes documentados de parâmetros nativos e filtro/cascatas quando possível; verificar distância, cintilação, vazamentos, memória e limites do atlas. |
| F2 — acabamento | Bloom mais natural, tonemapping/exposição, correção de cores, anti-aliasing, debanding e nitidez moderada | Shaders de pós-processamento existentes permitidos ou efeitos originais; preservar direção artística, pele e UI; evitar oversaturation, halos, esmagamento de sombras e brilho excessivo. |
| F3 — profundidade e AO | Contato de objetos com o cenário e percepção de volume (SSAO/MXAO; iluminação indireta screen-space opcional sem RT por hardware) | Confirmar profundidade por cena, detectar HUD e transparências; não duplicar AO/GI nativos. Evitar halos, ruído e escurecimento excessivo. |
| F4 — materiais | Resposta coerente de pedra, metal, tecido, madeira, etc. | Identificar convenções e slots suportados pelo renderizador; pequenos materiais de teste originais/autorizados; só usar PBR adicional quando o shader efetivamente o interpreta. Não inventar mapas para todo o jogo. |
| F5 — reflexão | Reflexos mais convincentes em água, vidro e superfícies adequadas | SSR seletivo ou melhorias em reflexos/probes nativos; respeitar roughness/máscara. SSR não vê objetos fora da tela. Evitar efeito cromado em tudo. |
| F6 — atmosfera e volumetria | Feixes de luz, névoa espacial, distância atmosférica e ambientes mais naturais | Começar por parâmetros documentados e efeitos depth-aware/god rays; distinguir aproximação screen-space de volume 3D com iluminação e oclusão reais. Verificar câmera, céu, interiores, partículas, custo. |
| F7 — dia e noite | Transições graduais de exposição, tonalidade, ambiente e iluminação por região | Estudar sistema de tempo e persistência, respeitar eventos e áreas com iluminação fixa. Primeiro nascer/pôr do sol quando suportado; noite plena só se o jogo comportar a mudança sem quebrar o visual/roteiro. Verificar saves, teleporte e cutscenes. |
| F8 — integração | Perfis Balanced/Ultra opcionais e ajustes específicos por ambiente | Testar composição e ordem dos efeitos, conflitos de DLL, custo acumulado, estabilidade, manutenção e rollback. |

Profundidade de campo (DOF) cinematográfica deve ser opcional, preferencialmente em cutscenes/foto e sem atrapalhar gameplay, menus ou legibilidade. Preservar partículas e efeitos mágicos; avaliar melhoria de brilho/contraste e não alterar mecânicas. HDR somente se a cadeia de cor/saída e monitor suportarem de verdade; não confundir brilho artificial com HDR real.

**Métodos em ordem de custo e risco:** configuração documentada → dependência compatível → pós-processamento original/permitido → extensão de API/loader → pesquisa de shader autorizado. Se não houver suporte, registrar limite e usar alternativa mais simples; não perseguir solução complexa por vaidade técnica.

**Marco M2:** demonstração dos efeitos em poucas cenas representativas, comparações com o pacote M1 e orçamento de desempenho aprovado. **Marco M3:** módulos integrados, configuráveis, estáveis e aprovados para uso real. Não prometer ciclos físicos, PBR universal ou volumetria verdadeira antes dos pilotos.

## 9. Fase G — generalização para outros jogos e engines

Manter um núcleo comum e adaptadores finos:

- **Comum:** inventário, esquema semântico de recursos, proveniência, classificador/IA, cache, modelos opcionais, políticas de tratamento, fila, manifests, qualidade, diagnóstico, compatibilidade, memória e evidências.
- **Por engine/build:** leitura/gravação de formatos, canais, espaços de cor, convenções de normal, referências material-textura, formatos de pacote, loader/SDK, backend gráfico, pontos de extensão documentados e prova de instalação.
- **Por jogo/projeto:** perfil artístico, regras comprovadas, seleção de modelos e efeitos, parâmetros, classes raras, conflitos e permissões. Não transportar shaders, arquivos, endereços, regras ou ativos de um jogo para outro sem aplicabilidade comprovada. Conhecimento de técnicas é reutilizável; conteúdo protegido não é.

Prioridade tecnológica existente: PhyreEngine/Final Fantasy, Unreal Engine 4/5, Unity, Creation Engine e REDengine, respeitando roadmap/issue #78. Para cada novo jogo, executar o menor piloto autorizado ponta a ponta: identificar → pesquisar → validar formatos → amostra → lote → empacotamento → teste e rollback. Registrar suporte por etapa, não simplesmente “engine suportada”. Nunca presumir que um efeito funciona em todas as engines.

Não criar cinco projetos simultâneos. O FFXII é o primeiro caso de produção; a generalização deve acontecer a partir das lições comprovadas, não atrasar sua entrega.

## 10. Organização do trabalho e próximos passos

| Responsabilidade | Modo de trabalho |
| --- | --- |
| Proprietário | Decide estilo, perfis e escopo, autoriza operações e valida visualmente no computador. |
| Claude | Continua o desenvolvimento já em curso dentro das diretrizes aprovadas: classificador, testes, rotas e automação; prepara procedimentos locais curtos e registra evidências. |
| GPT | Coordena, revisa, pesquisa alternativas, valida mudanças e documentação conforme acesso e permissões. |
| VM/CI | Testes de lógica, formatos originais/autorizados, compatibilidade e regressão. Não afirma resultados de RTX ou do jogo. |
| RTX 5070 local | Benchmarks comparáveis de GPU, prova real de carregamento e revisão visual sob controle do proprietário. |

### Checkpoint de trabalho (repetir a cada fase)

- Objetivo, build/commit e requisitos.
- O que foi feito / medido / visto no jogo, distinguindo os estados.
- Métricas, configurações, provas, desvios, falhas e decisões.
- Itens aprovados, preservados e pendentes, com ação e responsável.
- Próximo comando ou procedimento verificável, resultado esperado e reversão.
- Atualizar [HANDOFF.md](HANDOFF.md), [STATUS.md](STATUS.md), roadmap e benchmarks conforme aplicável; commits pequenos e PRs revisáveis. Não reabrir pesquisa concluída sem motivo.

### Próxima ação concreta

1. Deixar a rodada atual do Claude terminar; ler relatório e revisar as diferenças frente à auditoria de reconhecimento.
2. Rodar novo inventário local e medir as camadas com amostra independente, usando o fluxo existente.
3. Liberar as classes comprovadas, preparar e executar primeiro lote 2x na RTX 5070, conferir os resultados e validar um pacote local.
4. Corrigir pontualmente, expandir os lotes e concluir M1. Somente então partir para as primeiras experiências de sombras e pós-processamento (F1/F2), seguidas de atmosfera, materiais, reflexos e dia/noite.

**Regra de ouro:** entregar primeiro algo funcional, medir e melhorar incrementalmente. A modernização deve deixar o jogo mais agradável e estável — não transformar cada ideia interessante em um bloqueador da produção.

## Referências internas e técnicas

- [Reconhecimento de texturas](RECONHECIMENTO.md) · [chaiNNer](CHAINNER.md) · [Pacotes de texturas](TEXTURE_PACKS.md) · [Testes reais](TESTES_REAIS.md).
- [Modificação](MODIFICACAO.md) · [Benchmarks](BENCHMARK.md) · [ModScout](MOD_SCOUT.md).
- [FFXII na Steam (DirectX 11)](https://store.steampowered.com/app/595520/).
- [Documentação NVIDIA RTX Remix: compatibilidade](https://docs.omniverse.nvidia.com/kit/docs/rtx_remix/latest/docs/introduction/intro-compatibility.html) — motivo para não tratar Remix como solução pronta neste jogo.
- [Documentação NVIDIA Streamline: Ray Reconstruction](https://github.com/NVIDIA-RTX/Streamline/blob/main/docs/ProgrammingGuideDLSS_RR.md) — referência de complexidade, fora do plano atual.
