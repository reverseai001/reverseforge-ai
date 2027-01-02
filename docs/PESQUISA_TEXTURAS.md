# Pesquisa: organizar, remasterizar e distribuir texturas (01/01/2027)

Resposta à seção 1 do pedido de 01/01/2027 ([DIRETRIZES.md](DIRETRIZES.md), no fim). **Lido** quer dizer na página ou no repositório do autor; **busca** quer dizer só o resumo de uma busca, sem a página aberta; **medido** quer dizer aqui. O Nexus Mods recusa leitura automática, então tudo dele é “busca”. Nenhum arquivo, textura, lista ou código de mod foi copiado, com uma exceção, que tem licença MIT e crédito.

## O que se decidiu
| Pergunta | Resposta |
| --- | --- |
| Existe um programa aberto que separe texturas de qualquer jogo por personagem, chão, céu? | **Não achamos.** Existem listas por jogo, convenções de nomes e ordenadores por regras |
| Alguém já catalogou as texturas do FFXII? | Achamos nomes de 476 personagens e criaturas e o sentido das pastas (MIT). **Não achamos** um catálogo das texturas de mapas: a pasta diz onde a textura é usada, não o que mostra |
| Reaproveitar ou fazer? | Os nomes e pastas entram como **pacotes de conhecimento**. Regras, confiança e correções são código nosso, porque nada pronto as junta com licença compatível |
| IA que olha a imagem basta? | Não. Medido: acerta pouco em metal e chão. Entra como a palavra mais fraca, só para pedra e madeira, e só quando tem certeza |

## FINAL FANTASY XII
| Fonte | Licença | O que traz | Confiança | Uso aqui |
| --- | --- | --- | --- | --- |
| [ffxii-tza-tools](https://github.com/StyuDEV/ffxii-tza-tools) (lido) | MIT | Formatos documentados, `model_names.json` com 476 códigos, pastas, finais `_n`, `_spec`, `_dir`, e a pasta do carregador | Alta: os autores leram os arquivos do jogo | **Direto:** nomes em `texture_packs/ffxii.json`, com a licença ao lado |
| [ffxii-recomp](https://github.com/finalpantasy/ffxii-recomp) (documentos lidos) | MIT | Troca de texturas por hash, dependências e conflitos entre mods | Alta, mas é outro caminho: o jogo recompilado | Só fatos. O código vem do jogo e não é usado |
| [FF12-MO2-Plugin](https://github.com/FF12-Modding/FF12-MO2-Plugin) (lido) | BSD-2 | Mod Organizer 2 para o FFXII, com o carregador | Alta | Interoperar: os nossos ZIPs têm as pastas que ele espera |
| [External File Loader](https://www.nexusmods.com/finalfantasy12/mods/170) (busca) | Regras do Nexus | Lê `mods/deploy/ff12data/` antes do `.vbf` | Alta: três fontes dizem a mesma pasta, entre elas a [página 336](https://www.nexusmods.com/finalfantasy12/mods/336) | Destino dos pacotes. Você instala |
| Pacotes HD do Nexus [336](https://www.nexusmods.com/finalfantasy12/mods/336), 182 e 306 (busca) | Não permitem reuso | Texturas ampliadas por IA; o 336 tem 77,8 GB | – | Só prova de que o caminho existe |
| [ff12tza-utils](https://github.com/LuminaSapphira/ff12tza-utils) (lido) | MIT | Ferramentas de VBF | Média, parado | O motor já lê VBF |
| [ivalice-modding-manual](https://github.com/Mininixx/ivalice-modding-manual) | Sem licença | Guia | – | Não copiado |

## Outros jogos
| Jogo ou motor | Fonte | O que se aprende | Uso aqui |
| --- | --- | --- | --- |
| FFX/X-2 HD | Nexus [67](https://www.nexusmods.com/finalfantasyxx2hdremaster/mods/67), [315](https://www.nexusmods.com/finalfantasyxx2hdremaster/mods/315) (busca) | Dois caminhos: injeção por `UnX_Res\inject\textures`, e o carregador em `data\mods\ffx_data` | A confirmar com um arquivo real antes de virar pacote de conhecimento |
| FFIX | [Memoria](https://github.com/Albeoris/Memoria) (MIT) | Mods em pastas com prioridade entre elas | Ideia da ordem e dos conflitos |
| Skyrim | [Arcane University](https://wiki.beyondskyrim.org/wiki/Arcane_University:NIF_Data_Format) (lido) | Finais `_n`, `_msn`, `_s`, `_sk`, `_g`, `_m`, `_e`, `_p` e as pastas | `texture_packs/skyrim.json` |
| Cyberpunk 2077 | [Wiki do RED modding](https://wiki.redmodding.org/cyberpunk-2077-modding/for-mod-creators-theory/materials/textures) (busca) | `_d`, `_n`, `_m`, `_r`, `_rm`, com número atrás; texturas de cabeça para baixo | `texture_packs/redengine.json`, só os finais |
| The Witcher 3 | [Notas do Modkit](https://www.nexusmods.com/news/12625) e [guia do REDkit](https://wiki.redmodding.org/redkit-community-wiki/guides/modelling-and-texturing) (busca) | `_n` e `_s` viram grupos ao importar | Sem pacote próprio: falta a lista completa |
| Resident Evil (RE Engine) | [REEngine-Modding-Documentation](https://github.com/Havens-Night/REEngine-Modding-Documentation/wiki/Textures) (busca) | ALBM = cor e metal; NRMR = normal e rugosidade; ATOS = quatro máscaras. Duas fontes discordam sobre o ATOS | `texture_packs/reengine.json`; ATOS fica como “vários canais” |
| Metal Gear Solid V | [Nomes próprios de texturas](https://bobdoleowndu.github.io/mgsv/documentation/customtexturenames.html) (lido duas vezes) | Como trocar o nome de uma textura pelo hash do caminho. Só um exemplo de final: `_bsm` em um mapa de cor | Sem pacote: a página **não** tem a lista de finais, como esta linha dizia antes. Falta uma fonte |
| Dark Souls, Elden Ring | [Smithbox](https://github.com/vawser/Smithbox) (GPL-3.0) e a planilha de 2012 com mais de 5.000 texturas por tipo, área e função | O catálogo mais completo feito à mão que achamos | Apelidos são GPL: **não copiados**. Mostra que catalogar à mão funciona |
| GTA (RenderWare) | [txdedit](https://github.com/vaibhavpandeyvpz/txdedit), [Magic.TXD](https://github.com/FrannDzs/Magic.TXD) e a base do [gtastuff](https://gtastuff.com/) (busca) | O `.ide` liga modelo e textura: a categoria vem do **modelo** | Ideia: herdar a categoria do objeto que usa a textura (`asset-reference-map`) |
| Tales of Berseria | [Guia do berseria_model_tool](https://github.com/eArmada8/berseria_model_tool/wiki/Basic-Modding-Tutorial) (busca) | Lista de nomes de arquivos e troca por arquivos de correção | Nada a integrar agora |
| Star Wars: The Old Republic | [SWTOR-Textures-Upscaler](https://github.com/ZeroGravitasIndeed/SWTOR-Textures-Upscaler) | Separa por final do nome antes de ampliar | O motor já faz |
| Unreal (1999) | [ut_crispifier](https://github.com/butterwagon69/ut_crispifier) | Amplia e regrava pacotes antigos | Nada a integrar agora |
| Rome: Total War | [Guia da Feral](https://github.com/FeralInteractive/romeremastered/blob/main/documentation/techart_guides/Upscaling_RTW_Textures_to_Remastered.md) (lido) | O estúdio da remasterização descreve o próprio processo | Fidelidade: separar por tipo, conferir o alfa |
| Minecraft (Faithful) | [Base de texturas](https://docs.faithfulpack.net/pages/development/texture-database) (lido) | Cada uso de uma textura tem versões, caminho e autor | Ideia da procedência por textura |
| Emuladores (PCSX2, PPSSPP, Dolphin) | Documentação de cada um | Texturas trocadas pelo hash, sem nome nem categoria | Por isso a resposta pelos mesmos bytes vale entre projetos |
| Fallout, outros *Tales of*, Dragon's Dogma | – | Nada novo nesta pesquisa | Em aberto |

OpenGameArt e ModDB têm imagens e mods prontos, não catálogos de texturas de jogos. Servem como fonte de peças livres, uma licença por vez.

## Nomes de texturas por engine (01/01/2027, segunda rodada)
Lidos na página do autor, só os fatos. **Não pesquise de novo.**

| Engine ou acervo | Finais | Observação |
| --- | --- | --- |
| [Hedgehog Engine 2](https://hedgedocs.com/index.php/Hedgehog_Engine_2_-_Textures) | `_abd`, `_alp`, `_ems`, `_prm`, `_nrm`, `_fal`, `_flw` | `_prm` = especular, lisura, metal, AO; no Sonic Forces e no Rio 2016, os dois últimos trocados. Pacote `hedgehog2` |
| [Source 2, s&box](https://sbox.game/dev/doc/assets/naming-conventions.md) | `_color`, `_normal`, `_rough`, `_metal`, `_ao`, `_trans`, `_selfillum`, `_mask`, `_blend`, `_height` | Cada shader pode pedir outros. Pacote `source2` |
| Unreal ([guia de Allar](https://github.com/Allar/ue5-style-guide), MIT; [Spyro Reignited](https://franklygd.github.io/Spyro-Reignited-Trilogy-Asset-Replacement/Resources/Unreal-Reignited-Glossary)) | `_D`, `_N`, `_R`, `_A`, `_O`, `_B`, `_E`, `_S`, `_ORM`, `_ARM` | Hábito, não regra. `_M` é máscara **e** metal no mesmo guia: fica em aberto. Pacote `unreal` |
| [Poly Haven](https://polyhaven.com), [ambientCG](https://docs.ambientcg.com/updates/) | `_diffuse_1k`, `_nor_gl_1k`, `_arm_1k`; `_1K-JPG_Color`, `_NormalGL` | O tamanho fica no meio do nome; o motor o separa |
| [Metal Gear Solid V](https://mgsvmoddingwiki.github.io/Textures) | `_bsm` = cor | O único confirmado na página |

Elden Ring, The Witcher 3 e Source 1 só apareceram em buscas, sem página lida: não viraram pacote.

## Ferramentas para classificar
| Ferramenta | Licença | O que faz | Decisão |
| --- | --- | --- | --- |
| [imgmgr](https://github.com/Leohh123/imgmgr) (lido) | MIT | Ordena imagens por uma árvore de regras e mostra conflitos | Ideia dos conflitos à vista. Precisa de Qt; não integrado |
| [RTX Remix](https://docs.omniverse.nvidia.com/kit/docs/rtx_remix/latest/docs/toolkitinterface/remix-toolkitinterface-categories.html) (lido) | Aberto, com termos da NVIDIA | A pessoa marca céu, interface, partículas pela imagem na tela | Confirma: sem dados do jogo, quem decide é a pessoa |
| aetherium-forge | MIT | Só o projeto, sem código útil | Não |
| pbr-ml-classifier | Sem licença | Rede que diz o tipo de mapa | Não. O nosso `purpose.py` já o faz, medido |
| Patente US 11.488.342 | – | Rede neural que identifica mapas de material | Evitar treinar uma rede igual sem ler a patente |

## Modelos que olham a imagem (medidos aqui)
164 texturas CC0 cujo autor disse o material ([BENCHMARK, seção 40](BENCHMARK.md)).

| Modelo | Licença | Acerto, limpa | Acerto, 128 px em BC1 | Tempo por imagem (processador) |
| --- | --- | --- | --- | --- |
| SigLIP 2 base | Apache-2.0 | 80% | 69% | 0,37 s |
| CLIP ViT-B/32 (LAION) | MIT | 73% | 63% | 0,08 s |
| DINOv2 small, por vizinhos | Apache-2.0 | 68% | 63% | 0,11 s |
| Dizer sempre o mais comum | – | 59% | 59% | – |

DINOv3 (licença própria, com cadastro) e MobileCLIP2 (só pesquisa) ficaram fora. O estudo [MINC](https://arxiv.org/abs/1412.0623) e um [teste recente](https://arxiv.org/html/2603.17390), com 38% de acerto do CLIP em materiais, apontam o mesmo limite.

## Modelos de ampliação
A lista com licença, hash e medidas está em `texture-models` e em [TEXTURE_UPSCALE.md](TEXTURE_UPSCALE.md). Entraram o [UltraSharpV2 e o UltraSharpV2 Lite](https://huggingface.co/Kim2091/UltraSharpV2), do mesmo autor dos PBRify. A licença é **CC BY-NC-SA 4.0**: só uso não comercial, com crédito e a mesma licença. Os PBRify são CC0.

## Distribuir
- **Nexus Mods:** ampliação por IA precisa ser declarada, com explicação ([regras](https://help.nexusmods.com/article/28-file-submission-guidelines), [PC Gamer](https://pcgamer.com/games/nexus-mods-takes-the-valve-approach-to-ai-generated-content-no-outright-bans-but-mandatory-disclosures)) (busca). Cada pacote nosso leva esse texto pronto.
- **FOMOD:** o formato de instalador com escolhas do Mod Organizer 2 e do Vortex ([documentação](https://fomod-docs.readthedocs.io/en/latest/tutorial.html)). `SelectExactlyOne` resolve 2x ou 4x.
- As imagens continuam derivadas do jogo. Um pacote feito aqui não dá direito de publicar.

## O que o ReverseForge já tinha
`texture_sets` (lista, hashes, duplicatas, plano), `purpose` (tipo de mapa pelo material, formato, pixels e nome), `texture_names`, `modinstall` (instalar e desfazer com cópia), `phyre` e `vbf`. Faltava: dizer **o que a textura mostra**, com fonte e confiança; regras diferentes por categoria; e cortar o resultado em mods.

## Em aberto
1. Categoria herdada do modelo que usa a textura (`asset-reference-map`). É o que falta para os mapas do FFXII.
2. Um segundo jogo da PhyreEngine (FFX), depois de ver um arquivo real.
3. As avaliações feitas a olho no laboratório do FFXII não estão no projeto. Só a preferência foi registrada, sem números.

## Organização de pacotes do FFXII: o que ficou sem resposta (02/01/2027)
O PS2 HD Texture Pack (443), o The Zodiac Age Remastered (292) e o FF12specgen não puderam ser lidos: o Nexus recusa leitura automática, a busca não mostra a organização interna, e o repositório do FF12specgen não abriu como público. Nada sobre eles foi suposto. A parte 6 da etapa 6v de [TESTES_REAIS.md](TESTES_REAIS.md) lista só as pastas dos mods que o dono já tem. O que se sabe do External File Loader está em [CHAINNER.md](CHAINNER.md).
