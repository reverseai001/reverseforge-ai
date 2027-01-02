# Texturas: separar, ampliar por categoria e fazer mods

Do pacote do jogo até ZIPs que se instalam um a um. Pelo Studio ou por comando; o motor funciona sem o Studio. O pacote do jogo só é lido.

**Estado:** testado do começo ao fim com um VBF e uma pasta do tipo Skyrim feitos por nós, com instalação e volta reais em um jogo de teste. **Nenhum jogo comercial abriu um destes pacotes ainda** ([TESTES_REAIS.md](TESTES_REAIS.md), 6r).

## Pelo Studio
**Texturas IA**, **Usar uma pasta inteira**. Os quatro passos ficam na mesma página:
1. **Conferir:** o que cada textura é. **Objetos, materiais e mapas** classifica de novo, mostra a certeza e corrige várias de uma vez. Uma correção vale também para os mesmos bytes em outra pasta.
2. **Plano:** perfil, objetivo, escala, modelo, normais e dados. **Perfis e regras** cria, copia, muda e exclui; **Regra só desta pasta** não mexe no perfil; **Modelos** usa pastas suas sem copiar.
3. **Fazer:** tudo, uma amostra ou **Testar modelos** em texturas escolhidas; pausa e continuação; comparação lado a lado e **Ver em 3D**. Gostou de um modelo? **Só neste material** vira uma regra.
4. **Levar para o jogo:** copiar arquivos soltos, **Criar pacotes**, **Conferir ZIPs** e **Liberar espaço**.

Por comando fica só o que é raro: tirar texturas de um pacote do jogo (`take`), pacotes com lista sua (`--custom`) e o modelo que olha (`sort --look`).

## O caminho por comando, no FINAL FANTASY XII
```powershell
$rf texture-packs take "D:\...\FFXII_TZA.vbf" --out C:\ff12\tex --find "**/c1004/**" --authorized   # só o Vaan, em .dds
$rf texture-set add C:\projeto C:\ff12\tex --authorized                                          # dá um ID, T-...
$rf texture-set scan C:\projeto T-... --authorized
$rf texture-kinds sort C:\projeto T-... --game ffxii                                             # o que cada uma é
$rf texture-set settle C:\projeto T-... --scale 2 --model auto --goal remaster --rules regras.json
$rf texture-set run C:\projeto T-... --device gpu --authorized
$rf work-here C:\projeto --probe-gpu --authorized
$rf texture-packs plan C:\projeto T-...                                                          # nada é gravado
$rf texture-packs build C:\projeto T-... --out C:\ff12\mods --title "Meu FF12 HD" --authorized
$rf texture-packs check C:\ff12\mods\*.zip                                                       # no PowerShell, um por vez ou com --more
```

## Tudo de uma vez, sem o Studio
Uma **receita** em JSON diz de onde vêm as texturas, o plano, as escalas e os pacotes. Um comando faz os dez passos: computador, projeto, tirar do pacote, ler, classificar, planejar, ampliar, conferir, empacotar e conferir os ZIPs.
```powershell
$rf texture-pipeline recipe > receita.json          # um exemplo para editar
$rf texture-pipeline plan receita.json --authorized # o que seria feito
$rf texture-pipeline run receita.json --authorized --follow
$rf texture-pipeline run receita.json --only check verify --authorized   # só alguns passos
$rf texture-pipeline run receita.json --until sort --authorized          # parar depois da classificação
$rf texture-pipeline reports C:\projeto             # o que cada passada fez
$rf texture-set pause C:\projeto T-...              # de outra janela; depois, o mesmo run continua
$rf texture-set check C:\projeto T-...              # fila, log, linhas e resumo dizem o mesmo modelo?
```
- **Repetir o comando continua.** O que está pronto não é feito de novo, nem depois de uma queda. Uma passada interrompida nunca aparece como completa.
- `source` pode ser só `folder`, com texturas soltas, ou `package` com `find`: só o que foi pedido sai do pacote do jogo, e o pacote nunca é reconstruído.
- Cada relatório diz o modelo que fez cada textura, o que ficou no original e por quê. `reused` marca o que já estava pronto.
- Um pacote pronto nunca é gravado por cima: conteúdo novo vai para outra pasta.
- Um agente faz o mesmo pelo MCP, com `texture_work` ([MCP.md](MCP.md)).

## O que cada textura é
Três respostas que não dependem uma da outra (conteúdo, finalidade e material), cada uma com valor, confiança (`sure`, `likely`, `unknown`), quem disse e por quê:
- **object:** ground, walls, sky, architecture, vegetation, water, characters, skin, clothes, weapons, creatures, objects, interface, effects, other.
- **map:** color, normal, roughness, metallic, ao, height, specular, emissive, opacity, subsurface, packed, mask, other. O campo `as` guarda o nome exato (albedo ou diffuse, metalness, gloss, normal OpenGL ou DirectX), e `channels` o que há em cada canal de um mapa empacotado, como ORM. Uma letra que cada autor usa de um jeito (`_m`, `_s`, `_b`) fica em aberto.
- **stuff:** stone, wood, fabric, metal, skin, hair, leather, glass, sand, earth, water, plant, other.

Rugosidade, metal, oclusão e altura são quatro respostas diferentes, mesmo que as quatro sejam **tratadas** do mesmo jeito (`data`). Os mapas de um material ficam juntos: `parede_albedo`, `parede_normal` e `parede_ao` são um material só, e uma correção em um vale para os outros.

Quem fala, do mais forte ao mais fraco: você; os mesmos bytes, já respondidos; o pacote de conhecimento do jogo; materiais do projeto, pastas iguais do mesmo jogo e os modelos que usam a textura; palavras do caminho e pixels; a mesma imagem em outro tamanho; outras texturas do mesmo material; o modelo que olha a imagem. Duas fontes da mesma força que discordam deixam a resposta **em aberto**, com as duas à vista.

```powershell
$rf texture-kinds list C:\projeto T-... --where object=unknown
$rf texture-kinds correct C:\projeto T-... --where "path=**/sav0101/*" --to object=ground stuff=stone
$rf texture-kinds correct C:\projeto T-... --paths caminho\a.dds --to object=auto        # voltar atrás
```
Uma correção vale como certeza para a **mesma imagem** em qualquer projeto. Para pastas parecidas do **mesmo jogo** vira só uma dica, depois de três texturas e sem nenhuma contrária. Uma palavra do nome também vira dica (`same-word`), depois de dois materiais com a mesma resposta e nenhum contrário (BENCHMARK 45). Nunca vira regra para outros jogos. `--only-here` não ensina nada.

**Olhar a imagem** é opcional. Um modelo vê cada textura de cor uma vez, e todo `sort` e todo inventário usam o que ele viu ([RECONHECIMENTO.md](RECONHECIMENTO.md), 8):
```powershell
$rf texture-vision status                                   # o que há, licenças, tamanhos e o que falta
$rf texture-vision get dinov2-small --authorized            # 88 MB, Apache-2.0
$rf texture-vision look C:\projeto T-... --authorized       # ou um pacote: look FFXII_TZA.vbf --game ffxii --authorized
$rf texture-vision pick C:\projeto T-... --out C:\folhas --count 60 --authorized    # as figuras que representam mais outras
$rf texture-vision teach C:\folhas --authorized             # depois de preencher rotular.csv
$rf texture-vision ask C:\projeto T-... --model qwen3-vl-4b --count 100 --authorized # só o que sobrou
```
Na receita de `texture-pipeline`, `"vision"` aceita `"auto"` (usa o que estiver instalado), `"none"` ou uma lista de modelos. O SigLIP 2 precisa também de `pip install -e ".[eyes]"`; o DINOv2 e o DINOv3, só do PyTorch.

**Perguntar aos modelos** também é opcional: `sort --models PASTA-OU-PACOTE ... --authorized` lê os modelos do jogo (`.nif`, glTF, PhyreEngine, REDengine; soltos, em BSA, BA2, VBF ou `.archive`) e vê quais usam cada textura. Dois ou mais precisam concordar ([BENCHMARK.md](BENCHMARK.md), 41). A resposta fica guardada para os próximos `sort`.

**Um agente de IA conectado** vê o que ficou em aberto, por pasta, e pode sugerir (ferramenta `textures`, [MCP.md](MCP.md)). A sugestão entra como dica, com o nome de quem disse. O plano que ele propõe só vale depois de `texture-set settle C:\projeto T-... --proposed`.

## Pacotes de conhecimento
`texture-kinds packs` mostra os que há: `ffxii`, `skyrim`, `redengine`, `reengine`, `hedgehog2`, `source2` e `unreal`. Um pacote é um JSON com fontes e licenças, padrões de pasta, finais de nome, nomes de coisas e o lugar de um mod. Não tem código: nos padrões, `*` vale dentro de um nome, `**` vale qualquer pasta e `#` um algarismo. O seu entra com `texture-kinds packs --file meu.json --authorized`. O modelo a seguir é `reverseforge/texture_packs/skyrim.json`.

## Regras por categoria
Para valer em toda pasta nova, guarde a regra em um perfil ([TEXTURE_UPSCALE.md](TEXTURE_UPSCALE.md#your-own-profiles)). Para uma pasta só, use um arquivo.

`regras.json`, a última que serve decide:
```json
[{"where": {"object": "characters"}, "scale": 4, "model": "ultrasharp-v2"},
 {"where": {"stuff": ["stone", "wood"]}, "model": "pbrify-v4"},
 {"where": {"object": "interface"}, "keep": true},
 {"where": {"path": "**/c1004_01.dds"}, "scale": 2, "model": "none"}]
```
`where` aceita object, map, stuff, group e path. `keep` deixa a original. `model` é um ID, `auto` (o conselho, textura por textura) ou `none`. O plano mostra a escala do modelo (`native_scale`) e a do resultado (`scale`): um modelo de 4x pode entregar 2x.

| `--goal` | O que `auto` procura |
| --- | --- |
| `remaster` | UltraSharpV2, PBRify V4, PBRify SPAN V4, RealisticRescaler, nesta ordem: a preferência do dono, a olho. Nas medidas com texturas públicas o PBRify V4 fica na frente ([BENCHMARK.md](BENCHMARK.md), 38) |
| `faithful` | O modelo que menos muda os valores |
| `detailed` | O mais parecido com uma superfície real |
| `fast` | O mais barato que ainda ganha com folga |
| `creative` | O que mais cria detalhe, também o que não existia |

O Lanczos é só o controle das medidas (`--control`). Sem um modelo do plano no computador, a textura de cor **fica no original** e o plano diz isso. Normais, dados e interface ficam no original até você pedir `--maps exact`, que os amplia por cálculo, ou `--maps ai`, que experimenta um modelo nos mapas de um só canal ([TEXTURE_UPSCALE.md](TEXTURE_UPSCALE.md#maps-of-values-with-a-model-an-experiment)).

## Os mods
| Opção | Resultado |
| --- | --- |
| `--by category` | Chão e terreno; arquitetura; céu e nuvens; vegetação; personagens, pele e cabelo; roupas, armas e equipamentos; interface e efeitos |
| `--by object`, `map`, `stuff`, `group` | Um ZIP por resposta |
| `--maps normal roughness` | Só estes mapas |
| `--only ID` | Só estes pacotes, com os IDs que `plan` mostra |
| `--by theme` | As doze categorias da produção no FFXII: arquitetura, chão, céu, vegetação, objetos, personagens, NPCs, monstros, armas, tesouros, compartilhadas e outros. O que ninguém identificou sai à parte |
| `--by all` ou `scale` | Um ZIP completo |
| `--scales 2 4` | 2x e 4x como alternativas, que dizem isso uma da outra |
| `--custom lista.json` | Pacotes seus: `[{"title": "Mundo", "parts": [{"where": {"object": ["ground", "sky"]}, "scale": 2}]}]` |
| `--fomod` | Mais um ZIP que pergunta o que instalar (Mod Organizer 2, Vortex) |

Cada ZIP tem os arquivos nas pastas do jogo e, em `reverseforge/<pacote>/`, o manifesto, as somas SHA-256 e um LEIA-ME com instalação, volta, modelos, licenças e o texto sobre IA que o Nexus pede.
- Falta alguma textura: nada é feito. Com `--partial` o nome ganha `INCOMPLETO`.
- Separar por `map` ou `stuff` divide cor e relevo do mesmo objeto em dois mods. Por `object` eles ficam juntos.
- No FFXII cada arquivo é o **original do seu pacote com pixels novos**. Por isso o VBF precisa estar lá; `--package` diz onde, se mudou.
- `check` confere cada ZIP, aponta arquivos em comum e, com `--game-folder`, o que já está no jogo.
- Instalar e desfazer com cópia: a tela de mods do Studio, ou o seu gerenciador. À mão, só o LEIA-ME ajuda a voltar.

## Limites
- Os mapas do FFXII ficam sem categoria de objeto: a pasta diz o lugar, não o que a textura mostra. Use `group=map`, palavras, correções, ou o modelo que olha.
- Um ZIP tem até 1,5 GB ou 9.000 arquivos; acima disso sai em partes.
- Resultados que já estão em um ZIP podem ser apagados com `texture-set clean --kinds packed --zips ...`: primeiro a lista com um código, depois a exclusão. Os originais nunca entram.
- Nada é publicado, e o pacote não dá direito de publicar as imagens do jogo.
