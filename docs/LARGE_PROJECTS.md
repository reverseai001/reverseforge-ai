# v1.0 — arquivos grandes, processamento retomável e mods avançados

## Entrada sem enviar GB pelo chat

Mantenha o jogo autorizado na sua máquina, Codespaces privado ou armazenamento autorizado. O repositório do motor é público e deve conter apenas código original e documentação. Nunca publique executáveis, arquivos de texturas originais, áudio, credenciais ou resultados privados. Primeiro gere um inventário sem extrair nem executar:

```sh
reverseforge file-inventory /caminho/recursos --out inventory.json --authorized
```

Calcula hashes em blocos de 1 MiB, até 10.000 entradas; se parcial, divida por pastas. O relatório pode conter caminhos sensíveis; compartilhe apenas metadados autorizados e não envie o conteúdo sem necessidade. Um arquivo muito grande não precisa caber em RAM ou no chat para ser inventariado. A ferramenta não transfere arquivos para o ambiente de execução; usuário precisa fornecer acesso por armazenamento autorizado. Formato proprietário/arquivo de recursos ainda requer extrator apropriado, e não é processado como imagem. Tools de IA em sessões separadas não compartilham automaticamente o filesystem do Codespaces.

## Upscale 2x por lotes

Para imagens coloridas autorizadas já extraídas (PNG/JPEG/TGA/DDS/BMP/WebP; caminhos portáveis ASCII sem links, dimensões até 2048 para saída 4096):
```sh
reverseforge texture-batch-init ./inputs/colors --out runs/batch --backend lanczos --authorized
reverseforge texture-batch-run ./inputs/colors runs/batch --limit 20 --authorized
reverseforge texture-batch-status runs/batch
```
Repita a segunda linha para continuar. O lote grava manifesto e recibos por item, verifica hashes, não sobrescreve resultados alterados. As saídas ficam em items/<id>/image.png com recibo contendo caminho original. Os resultados são publicados atomicamente por item; interromper não invalida os itens já finalizados. Arquivo de imagem completo ainda é decodificado em memória; arquivos gigantes ou formatos especiais exigem ferramenta tiled/streaming adequada. Este método é Lanczos, **não IA**. Não use em normal maps, máscaras, fontes ou atlas sem o pipeline correto.

Para o adaptador opcional **Real-ESRGAN x2plus**, instale versão confiável do [projeto oficial](https://github.com/xinntao/Real-ESRGAN) e modelo x2plus separadamente. Use ambiente isolado sem rede ou credenciais; scripts e pesos PyTorch podem executar código na carga, portanto só use fontes verificadas e autorizadas. O ReverseForge não baixa nem instala pesos. Em init/run forneça `--backend realesrgan` (apenas init), `--script /caminho/inference_realesrgan.py --weights /caminho/RealESRGAN_x2plus.pth`. Confere hashes do script/pesos a cada execução e invoca modelo/escala 2, tiles 128 e FP32, com timeout. Verifica dimensões e presença de alfa, não qualidade gráfica; CPU pode ser lento, GPU recomendada para lotes grandes. **Adaptador simulado em testes; inferência de IA real ainda não validada.** Não envia imagem à API. Não faça uma release pública de ativos derivados sem permissão; alternativa é distribuir código que gere o resultado localmente a partir dos arquivos autorizados.

## ZIPs grandes para releases

```sh
reverseforge mod-package-parts release.json --payload staging --out runs/release-large --part-mib 1024 --authorized
reverseforge mod-verify-parts runs/release-large
```

Usa o manifesto comum/Nexus v0.8 com allowlist (até 10.000 arquivos), lê e grava em blocos, ZIP_STORED (sem recompressão), estima espaço e verifica limite real de cada arquivo ZIP. Partes independentes entre 1 e 1536 MiB, padrão 1024. Não concatenar partes; instalar todas as necessárias segundo o SDK/loader. Arquivo individual maior que a parte será rejeitado; use armazenamento autorizado com limites apropriados ou um formato de distribuição suportado, sem quebrar um arquivo arbitrariamente. Não altera regras de armazenamento de serviços. Não faz upload nem usa Git LFS automaticamente. [GitHub Releases](https://docs.github.com/en/repositories/releasing-projects-on-github/about-releases) documenta assets abaixo de 2 GiB; [Codespaces billing](https://docs.github.com/en/billing/concepts/product-billing/github-codespaces) informa custos de compute/armazenamento. Arquivos originais nunca entram na release. Recibo não assinado, sem teste de instalação ou malware. Para compartilhar, autor deve revisar direitos e escolher destino permitido. Para dados temporários, baixar/transferir outputs permitidos antes de encerrar ambiente e remover intermediários quando não forem mais necessários.

## Modding avançado

```sh
reverseforge mod-plan qol --authorized
reverseforge mod-plan offline-cheat --authorized
reverseforge mod-plan bugfix --authorized
reverseforge mod-plan dlss --authorized
reverseforge mod-plan ray-reconstruction --authorized
reverseforge mod-plan blackwell --authorized
```

Perfis produzem requisitos e critérios de teste, não patches. Qualidade de vida: controle/configuração, acessibilidade, redução de repetição e compatibilidade de saves. Cheats somente offline, em jogo próprio/autorizado, opt-in reversível, sem vantagem online, anti-cheat ou DRM bypass. Correção de bugs: capturar reprodução, comportamento esperado e observado, teste regressivo antes/depois e rollback. Exemplo original:

```sh
reverseforge practice-demo --damage 30
reverseforge practice-demo --damage 30 --practice --qol
```

Vida 70 e 100 respectivamente; proteção de prática recusada com modo online (fixture de demonstração, não patch de jogo).

DLSS Super Resolution, Ray Reconstruction e otimizações Blackwell: exigem renderer fonte ou integração autorizada pelo SDK, versão do jogo, suporte GPU/driver, buffers e acesso ao pipeline. Ray Reconstruction exige sinal ray-traced ruidoso e buffers específicos, incluindo profundidade linear e movimento, não cria ray tracing a partir de texturas. [NVIDIA Streamline](https://developer.nvidia.com/rtx/streamline) e [guia RR](https://github.com/NVIDIA-RTX/Streamline/blob/main/docs/ProgrammingGuideDLSS_RR.md). Planeje disponibilidade por feature, fallback e testes de qualidade, frametime, memória e latência no hardware real. Não instale DLLs de fontes desconhecidas, não prometa suporte universal e não há integração NVIDIA real nesta versão. O Codespaces Linux pode hospedar análise, não substitui avaliação no GPU/Windows compatível.

## Validação

`scripts/verify-large-workflow.sh` produz 192 MiB de dados sintéticos esparsos, cria três ZIPs verificados, processa três imagens originais em duas etapas (Lanczos 2x) e registra recibos. Nenhum jogo, acesso ao hardware NVIDIA, inferência de IA ou upload é feito.

[Validação na nuvem](https://github.com/reverseai001/reverseforge-ai/actions/runs/52141480130): 93 testes, 192 MiB sintéticos em 3 ZIPs independentes verificados e retomada do lote Lanczos 2x. Não testado com pacote real multigigabyte, inferência de IA ou hardware NVIDIA.
