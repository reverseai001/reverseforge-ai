# v0.7 — perfis, dependências e adaptadores

## Identificar a engine por indícios

```sh
reverseforge engine-profile ./copia-autorizada-do-jogo --authorized
reverseforge dependencies ./inputs/executavel --out runs/deps --authorized
```

A inspeção limita a quantidade/profundidade de entradas e ignora links simbólicos. Registra caminhos observados (não lê os conteúdos). Combina indícios de Unity Mono e IL2CPP, reconhece marcadores de projeto Godot, Unreal, Unity e Fabric. Todos os resultados sobre engine/backend são inferências, sem confirmação de versão ou compatibilidade. Se houver indícios conflitantes, mantém ambos. O relatório não decodifica metadata nem altera binários. Dependências ELF/PE são nomes diretos reportados por readelf/objdump, não resolução de dependências em runtime. Não execute o alvo.

Referências: [Unity](https://docs.unity3d.com/), [Godot](https://docs.godotengine.org/en/latest/tutorials/scripting/filesystem.html), [Unreal](https://dev.epicgames.com/documentation/en-us/unreal-engine/opening-an-existing-unreal-engine-project).

## Java/Android e .NET

```sh
reverseforge tool-inspect inputs/app.apk --tool jadx --class-name nome.Classe --out runs/jadx --authorized
reverseforge tool-inspect inputs/biblioteca.dll --tool ilspycmd --out runs/ilspy --authorized
```

JADX suporta JAR, APK ou DEX reconhecido, uma classe por chamada. Sem extração de recursos; o resultado de fonte é limitado e registrado por SHA-256. Não se trata de reconstrução universal. ILSpy funciona apenas quando o cabeçalho PE sinaliza CLR; assemblies fictícios e IL2CPP nativo não são tratados como C# gerenciado. Os parsers externos devem rodar isolados, com permissão para a análise, sem executar o alvo. Insumos e relatórios privados ficam fora do Git público.

Instalação opcional para smoke test: JDK 17 e .NET 8, `bash scripts/install-static-adapters.sh /pasta/nova`; adicione os dois diretórios indicados ao PATH. JADX 1.5.3 vem do [release oficial](https://github.com/skylot/jadx/releases/tag/v1.5.3), com SHA-256 fixado conforme [receita REMnux](https://github.com/REMnux/salt-states/blob/master/remnux/tools/jadx.sls) (não checksum independente fornecido pelo fabricante). ILSpy 9.1.0.7988 é fixado via [NuGet](https://www.nuget.org/packages/ilspycmd/9.1.0.7988). Nenhuma instalação automática em máquinas do usuário.

## Modding autorizado com Unity

```sh
reverseforge mod-scaffold --kind unity --slug score_rules --out runs/unity-package --authorized
```

Gera um pacote fonte UPM original (package.json, asmdef, classe de pontuação C# e manifest de hashes). Importar via Package Manager no projeto fonte autorizado e chamar a classe pelo próprio código. Não injeta DLLs em jogos compilados nem contorna proteção. A classe pode ser compilada com .NET; isso não testa editor/runtime Unity. Consulte [manifesto UPM](https://docs.unity3d.com/Manual/upm-manifestPkg.html). A análise de indícios do backend não garante que um jogo tenha SDK oficial.

O guia v0.6 descreve a situação anterior. Para o progresso atual, consulte docs/STATUS.md.

Validação: [60 testes e smoke real na nuvem](https://github.com/reverseai001/reverseforge-ai/actions/runs/52137342948). JADX decompilou JAR original e ILSpy decompilou DLL original. O helper Unity compilou com .NET 8, sem abrir o editor. APK/DEX reais, WABT e execução Unity não validados.
