# v0.6 — ferramentas de análise e modding autorizado

Use o motor público para métodos e código original. Cada alvo permanece no respectivo projeto privado. Prefira SDKs, APIs de modding documentadas e conteúdo original, sem burlar DRM, anticheat, controles de acesso ou alterar servidores sem permissão.

## Selecionar ferramentas

```sh
reverseforge tool-plan /caminho/arquivo.jar --authorized
reverseforge tool-plan --engine godot --authorized
reverseforge tool-plan /caminho/jogo.exe --engine unity --authorized
```

O formato é lido do cabeçalho; a engine informada é uma declaração, não detecção confirmada. O plano distingue ferramenta integrada, adaptador, gerador e recomendação. Não instala programas.

| Tipo | Ferramentas | Implementação |
|---|---|---|
| ELF/PE/Mach-O nativo | Ghidra, binutils | v0.2–0.4; Ghidra validado com ELF original |
| Java/JAR | javap, JADX | javap adaptador estático; JADX recomendado |
| .NET/PE gerenciado (incl. alguns projetos Unity) | ILSpy CLI | adaptador opcional; não trata IL2CPP como .NET gerenciado |
| WebAssembly | WABT wasm-objdump | adaptador opcional |
| Android APK | JADX | recomendado, não integrado |
| Análise complementar | radare2, angr | recomendados; não integrados |
| Godot 4 com projeto fonte autorizado | EditorPlugin | gerador de extensão de editor |
| Unity, Unreal, Minecraft/Fabric | SDK/API do jogo, documentação | recomendados; sem adaptador ou build automático |

Referências oficiais: [javap](https://docs.oracle.com/en/java/javase/17/docs/specs/man/javap.html), [ILSpy](https://github.com/icsharpcode/ILSpy), [JADX](https://github.com/skylot/jadx), [WABT](https://webassembly.github.io/wabt/doc/wasm-objdump.1.html), [Godot plugins](https://docs.godotengine.org/en/stable/tutorials/plugins/editor/making_plugins.html).

## Adaptadores estáticos (instale ferramentas confiáveis à parte)

```sh
reverseforge tool-inspect inputs/fixture.jar --tool javap --class-name ForgeFixture --out runs/java --authorized
reverseforge tool-inspect inputs/fixture.wasm --tool wasm-objdump --out runs/wasm --authorized
reverseforge tool-inspect inputs/assembly.dll --tool ilspycmd --out runs/dotnet --authorized
```

Os destinos devem ser novos. Relatório JSON preserva hash do alvo, stdout e stderr limitados, estado do processo e limitações. Não executa o alvo. Parsers externos não são sandbox: para arquivos desconhecidos, use ambiente isolado sem credenciais ou rede. Não há instalação automática nem recuperação universal de código. ILSpy e WABT ainda precisam de validação com binários reais; não confunda testes simulados com análise de verdade.

## Vincular resultados ao projeto

No projeto separado, quando a tarefa estiver reservada por um agente, guarde relatórios, pacotes, propostas, diagnósticos e manifests sob runs/. Exemplo:

```sh
reverseforge project-task ./projeto estudo attach --project-id ID --revision REV --actor gpt --note "Relatório estático" --artifact runs/java/tool-report.json
reverseforge project-verify-artifacts ./projeto
```

Use ID/revisão atual. Somente o dono em tarefa ativa pode registrar um arquivo. O ledger guarda caminho relativo, SHA-256 e tamanho; a verificação identifica alteração ou ausência local. Não prova origem/correção dos bytes. O conteúdo permanece em runs/ ignorado; não publique hashes, nomes ou metadados sensíveis, nem sincronize arquivos privados sem autorização. O histórico é compartilhável apenas em repositório autorizado.

## Modding na prática

**Godot**: extensão de editor original, que adiciona um item de menu e o remove ao desativar.
```sh
reverseforge mod-scaffold --kind godot --slug forge_tools --out runs/godot-addon --authorized
```
O gerador cria addons/, plugin.cfg, plugin.gd, instruções e manifest de hashes. Copie a pasta do addon ao projeto fonte autorizado e habilite pelo editor. Ainda não foi testado dentro do Godot real; não é mod runtime para um executável de terceiros.

**Demonstração runtime data-only**: uma API de regras do jogo de pontuação original do ReverseForge, sem executar código de mods.
```sh
reverseforge mod-demo --coins 3 --enemies 2 --finished
reverseforge mod-scaffold --kind rules-demo --slug bonus_mod --out runs/score-mod --authorized
reverseforge mod-demo --rules runs/score-mod/rules.json --coins 3 --enemies 2 --finished
```
Resultado esperado: 230 sem mod e 330 com o mod. A aplicação valida schema, alvo e limites dos valores. Esse exemplo prova apenas o fluxo data-only no fixture original, não compatibilidade com jogos comerciais.

Para um alvo específico, documente versões do jogo/engine/SDK, método de extensão permitido, escopo, ambiente de teste e instruções de desinstalação. Desenvolva em branch, use ativos originais e registre testes e revisões pelo ledger.

Validação na nuvem: 49 testes e [javap real](https://github.com/reverseai001/reverseforge-ai/actions/runs/52135441992) com JDK 17 e fixture original.

## Compilar um mod em C# e abrir 7z ou RAR (4.5.0)
Pela janela, em **Mods & jogos**; ou por comando:
```sh
reverseforge mod-build PROJETO ID... --game G-ID                     # o que seria usado e o que falta
reverseforge mod-build PROJETO ID... --game G-ID --name Meu.Mod --authorized
reverseforge package-open PROJETO ID --authorized
```
- `mod-build` cria a tarefa `compile`, que roda só o compilador de C# de um SDK do .NET já instalado. MSBuild, NuGet, analisadores e geradores de código ficam de fora, porque um arquivo de projeto ou um pacote pode executar comandos durante a compilação. De um `.csproj` são lidos o nome, `unsafe`, `Nullable`, `ImplicitUsings` e as constantes; o resto aparece como ignorado.
- As DLLs vêm do jogo vinculado: as dele (`Managed`, ou `interop` em IL2CPP) e as do BepInEx ou do MelonLoader. Elas vão para um único ZIP no projeto. A pasta do jogo só é lida, e esse ZIP não pode ser publicado.
- Ainda não dá: pacotes do NuGet, vários projetos em uma compilação e agentes que compilam sozinhos.
- Uma DLL que compila não prova que o mod funciona no jogo.
- `package-open` usa o `tar.exe` do Windows, o bsdtar ou o 7-Zip que já existir, não instala nada e grava um ZIP no projeto; o original fica como está. Limites: 10.000 arquivos, 8 GB e 15 minutos. Atalhos e caminhos que saem da pasta são recusados. Pacotes com senha não abrem.
- Modelos novos de `mod-scaffold`: `bepinex6-il2cpp`, `melonloader`, `fabric` e `reshade`.
- Jogos Godot com o Godot Mod Loader: `mod-scaffold --kind godot-mod --slug meu_mod` cria `mods-unpacked/local_author-meu_mod`. Troque `local_author` pelo seu nome, empacote a pasta `mods-unpacked` em um ZIP e instale o ZIP pela janela: ele vai inteiro para `mods`, ao lado do jogo. **Ver quais iniciariam** segue as regras do carregador 7.0.1.
