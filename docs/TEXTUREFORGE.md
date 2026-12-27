# TextureForge v0.9

Módulo de mods gráficos para projetos próprios ou autorizados. Executa CPU no Codespaces, sem GPU ou API de IA para a geração procedural. O motor base permanece sem dependências; TextureForge usa Python 3.11+ e Pillow 13.0.0 (extra `textures`). O Codespaces usa Python 3.12; reconstruir ambiente e executar `python -m pip install -e '.[textures]'`. Instalação depende de acesso ao PyPI. Nenhuma textura proprietária é obtida de fora.

## Criar materiais originais

```sh
reverseforge texture-generate --style stone --size 256 --seed 2026 --out runs/material --authorized
reverseforge texture-inspect runs/material/albedo.png --authorized
```

Estilos: `stone`, `wood`, `metal`. Resoluções: 64, 128, 256, 512, 1024. Ruído procedural com amostragem periódica e seed reproduzível no mesmo ambiente. Não é gerador fotorrealista nem IA de imagem. Seis PNGs:

| Arquivo | Semântica |
|---|---|
| albedo.png | Cor destinada a sRGB |
| height.png | Altura em escala de cinza |
| normal.png | XYZ normal codificado, Y positivo para cima |
| roughness.png | Rugosidade linear |
| metallic.png | Metalicidade linear |
| ao_approx.png | Oclusão local aproximada, não bake físico |

Manifesto registra seed, resolução, papéis dos mapas, SHA-256 e versão do Pillow. A amostragem é periódica; material não foi renderizado dentro de jogo.

## Converter e otimizar

```sh
reverseforge texture-convert runs/material/albedo.png --format dds --compression DXT1 --out runs/dds --authorized
reverseforge texture-convert runs/material/normal.png --format tga --normal-y-flip --out runs/normal-tga --authorized
reverseforge texture-mipmaps runs/material/albedo.png --semantic color --out runs/albedo-mips --authorized
reverseforge texture-mipmaps runs/material/normal.png --semantic normal --out runs/normal-mips --authorized
```

Entrada autorizada PNG/JPEG/TGA/DDS/BMP/WebP, 8 bits, até 4096 por lado/64 MiB e 16 M pixels; não aceita cubemap, array, volume, HDR, sequência animada ou formato proprietário. Saída PNG/TGA/DDS. DDS uncompressed, DXT1 ou DXT5, verificado com leitura; DXT1 rejeita pixels transparentes. DXT é com perdas. O conversor só usa imagem base, não preserva mipmaps ou perfis de cor. Não confunda extensão com compatibilidade: confirme formato, cor, canais, alfa, dimensões e convenção do normal exigidos pelo alvo.

Mipmaps: PNGs separados, dimensões potência de dois até 2048, opacos, redução BOX; linearização sRGB para cor sem perfil incorporado e renormalização para normais XYZ. Não embute mipmaps em DDS, nem preserva cobertura alfa. Para cadeias DDS nativas/BC5/BC7/arrays/formatos especiais, DirectXTex/texconv e Compressonator são candidatos **não integrados**. ImageMagick, Blender, Material Maker e Real-ESRGAN também não estão integrados. Referências: [Pillow](https://pypi.org/project/pillow/13.0.0/), [DirectXTex](https://github.com/microsoft/DirectXTex).

## Mods e Nexus

1. Identifique engine, documentação do jogo/SDK e layout autorizado.
2. Crie ou forneça texturas originais/autorizadas em armazenamento privado; ChatGPT pode criar imagens separadamente quando solicitado, mas o módulo não chama ImageGen nem modelos externos.
3. Converta para o formato realmente suportado. Não substitua ativos de um jogo em sua instalação sem autorização e backup.
4. Registre o manifesto por hash no ledger do projeto. Use `mod-release-init` e `mod-package` da v0.8, com arquivos, destinos, direitos/creditos, AI disclosure, dependências e instruções de instalação/desinstalação. O manifesto de textura por si só não define o layout do jogo.
5. Verifique ZIP e recibo; teste no jogo autorizado. Pacotes não testados permanecem rascunhos.

`scripts/verify-textures.sh` cria um material original de 128 px, converte DXT1, gera 8 mipmaps de normal e empacota seis mapas em ZIP Nexus demonstrativo. Não usa assets de terceiros, não publica nem instala nada. Testes de renderização no jogo, compatibilidade real e Codespaces reconstruído permanecem pendentes.

## Limites e próximos passos

Não há reempacotamento de assets proprietários, criação de mods universais ou detecção automática de layout do jogo; não há GPU/IA externa. Priorizar adaptadores de formatos e SDKs específicos quando houver alvo autorizado.

[Validação real no GitHub Actions](https://github.com/reverseai001/reverseforge-ai/actions/runs/52139966523): 83 testes, Pillow 13.0.0, geração procedural, DDS DXT1, oito níveis de normal, seis arquivos no pacote e verificação de recibo. Nenhum upload, geração por IA externa ou renderização dentro de jogo.
