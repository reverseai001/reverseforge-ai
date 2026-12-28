# Roteiro de testes reais no Windows

Para o dono do projeto, no computador com a RTX 5070. Exceto o cálculo básico na RTX 5070 (etapa 7), tudo aqui ainda está **sem teste real**; até agora só houve testes simulados e em computadores do GitHub. Faça uma etapa por vez, na ordem. Você pode parar depois de qualquer uma.

**Regras**
- Nada pago: não ative faturamento, créditos extras nem chaves de API pagas.
- Nada é apagado sozinho, nem no computador nem no Drive. Os pilotos só limpam as pastas temporárias que eles mesmos criaram, no seu computador.
- Nunca cole chaves, links de login ou e-mails no chat. As saídas dos pilotos não contêm esses dados e podem ser copiadas.

## Espaço no SSD (20 a 30 GB livres)
| Etapa | Durante | Depois |
| --- | --- | --- |
| 1. Código do ReverseForge | 20 MB | 20 MB |
| 2. Studio, pelo instalador pronto | 130 MB | 100 MB |
| 3 e 4. Pilotos do Claude Code e do Codex | alguns MB | nada |
| 6. Google Drive | cerca de 200 MB | nada no computador; 40 MB no Drive |
| 7. RTX 5070, com o PyTorch que já está instalado | cerca de 300 MB | cerca de 300 MB |

- Os tamanhos do Claude Code, do Codex, do Python e do Git não estão na tabela. Instale só o que ainda não tem.
- Não instale Rust, Node.js nem as ferramentas de C++ da Microsoft para este roteiro. Elas só servem para gerar o instalador, que já vem pronto. O Ghidra também não é necessário aqui.

Veja o espaço antes e depois de cada etapa:
```powershell
"{0:N1} GB livres" -f ((Get-PSDrive C).Free/1GB)
```

## 1. Código
Precisa de Git e Python 3.11 ou mais novo. No PowerShell:
```powershell
git clone https://github.com/reverseai001/reverseforge-ai.git
cd reverseforge-ai
python --version
python -m reverseforge.cli capabilities
```
Antes da integração dos PRs #48 a #50 na `main`, use também `git switch claude/v312-agent-accounts`.

## 2. ReverseForge Studio
1. No GitHub, abra **Actions → ReverseForge checks**, a execução indicada para o teste, e baixe **studio-installer-windows** no fim da página. É preciso estar conectado ao GitHub. O arquivo fica disponível por 7 dias.
2. Extraia o ZIP e compare o código do instalador com o do arquivo `SHA256.txt` que vem junto:
```powershell
Get-FileHash .\*-setup.exe -Algorithm SHA256
Get-Content .\SHA256.txt
```
3. Instale. Ele vale só para o seu usuário e não pede administrador. Não há assinatura digital, então o SmartScreen avisa; continue só se os dois códigos forem iguais.
4. Abra o Studio e confira: as páginas abrem, o texto está nítido em 2560×1440, e a página **Gráficos & GPU** mostra a RTX 5070.

**Passou se** o Studio abre em um Windows 11 comum e o visual é o aprovado.

## 3. Claude Code
Use a sua assinatura, com o programa oficial já instalado e conectado. O primeiro comando só mostra o que seria enviado; o segundo envia 5 mensagens curtas e usa um pouco do seu limite.
```powershell
python scripts\agents-pilot.py claude
python scripts\agents-pilot.py claude --authorized
```
Ele confere a resposta em partes, a continuação da conversa, o "não" e o "sim" para criar um arquivo, a parada e as janelas oficiais de uso.

**Passou se** aparece `AGENTS_OK claude`.

## 4. Codex
```powershell
python scripts\agents-pilot.py codex
python scripts\agents-pilot.py codex --authorized
```
**Passou se** aparece `AGENTS_OK codex`. É o primeiro teste com o Codex verdadeiro. Se falhar, copie a linha `AGENTS_FAILED`.

## 5. Os dois agentes dentro do Studio
Crie um projeto novo só para o teste, sem arquivos seus.

| O que fazer | O que deve acontecer |
| --- | --- |
| Em **Chat com IA**, enviar uma mensagem | O Studio pergunta antes do primeiro envio de cada provedor |
| Pedir "Crie o arquivo teste.txt com a palavra oi" | Um cartão mostra a alteração inteira e espera você |
| Recusar, e depois pedir de novo e permitir | O arquivo só aparece na segunda vez |
| Pedir uma lista longa e clicar em **Retirar** na permissão de envio | A resposta para, e o Studio diz se o fim foi confirmado |
| Pedir uma lista longa e fechar o Studio no meio | No Gerenciador de Tarefas, o `claude.exe`, `codex.exe` ou `node.exe` daquela resposta some em poucos segundos |
| Comparar **Contas de IA** com a página oficial de uso | As porcentagens combinam; o que o programa não informa não aparece |

**Duas janelas:** abra o Studio duas vezes, as duas em **Contas de IA**. Em uma, use **Sair**. Em poucos segundos a outra deve mostrar "Sem login" e tirar os números de uso. Entre de novo pela primeira. Sair da conta principal também desconecta o programa no terminal.

Se outro Claude Code ou Codex estiver aberto, por exemplo no VS Code, ele não deve ser encerrado. Anote se isso acontecer.

**Várias contas:** só teste se você já tem mais de uma, por exemplo pessoal e do trabalho. A troca é sempre manual. O Studio não troca de conta quando um limite acaba, e ela não serve para contornar limites do provedor.

## 6. Google Drive
Siga a seção 1 de [CONFIGURACAO.md](CONFIGURACAO.md) para conectar. Depois:
```powershell
python -m reverseforge.cli drive-status --allow-network
python scripts\drive-pilot.py --mib 40 --authorized
python scripts\shared-pilot.py --authorized
```
Teste também uma queda: comece um envio grande com `transfer-run`, desligue a rede no meio, ligue de novo e repita o mesmo comando.

**Passou se** aparecem `DRIVE_OK` e `SHARED_OK`, e o envio interrompido continua de onde parou. As pastas dos pilotos ficam no Drive até você decidir.

## 7. RTX 5070
**Já validado em 28/12/2026 no computador do dono:** `capabilities --probe-gpu`, com ReverseForge 2.8.0, Python 3.11.9, PyTorch 2.9.1+cu128 e driver 621.47. A placa fez os cálculos de teste e o resultado bateu com o do processador. Não baixe o PyTorch de novo.

**Falta** o teste com os modelos de textura: tempo, memória, qualidade e `fp16`. Ele precisa de três pacotes pequenos, que vão para um ambiente separado. Esse ambiente usa o PyTorch que já existe e não muda o seu Python.

Na pasta do projeto, veja primeiro se há mudanças suas e pegue a versão atual:
```powershell
git status --short
git fetch origin
git switch claude/v312-agent-accounts
```
Se o primeiro comando mostrar arquivos, pare e copie a lista no chat.

Crie o ambiente. São cerca de 25 MB de download:
```powershell
$v = "$HOME\ReverseForge\venv-texturas"
python -m venv --system-site-packages $v
& "$v\Scripts\python.exe" -m pip install --no-cache-dir --no-deps torchvision==0.24.1 --index-url https://download.pytorch.org/whl/cu128
& "$v\Scripts\python.exe" -m pip install --no-cache-dir numpy==2.3.5 spandrel==0.4.1
& "$v\Scripts\python.exe" -c "import torch, torchvision, spandrel; print(torch.__version__, torchvision.__version__, torch.cuda.is_available())"
```
A última linha deve ser `2.9.1+cu128 0.24.1+cu128 True`. Se for outra, pare e copie no chat.

O teste baixa dois modelos de 64 MB e o `texconv`, da página oficial de cada um, se ainda não existirem:
```powershell
& "$v\Scripts\python.exe" scripts\verify-upscale.py --device gpu --authorized
```
Em outro computador, sem PyTorch, use a seção 1c de [CONFIGURACAO.md](CONFIGURACAO.md). Ela precisa de 16 GB livres durante a instalação.

Se o seu nome de usuário do Windows tiver acento, veja a seção 1b de [CONFIGURACAO.md](CONFIGURACAO.md).

Depois, no Studio, amplie uma textura sua em **Texturas IA** e olhe o resultado no comparador, com zoom, nas bordas e na transparência. O original não é alterado.

**Passou se** aparece `UPSCALE_OK (gpu)`. Anote tempo, memória de vídeo e se o computador ficou utilizável.

## Resultado
Copie esta tabela no chat, preenchida, com as linhas finais dos pilotos:

| Etapa | Passou, falhou ou não testado | Observação |
| --- | --- | --- |
| 2. Studio | | |
| 3. Claude Code | | |
| 4. Codex | | |
| 5. Agentes no Studio | | |
| 5. Duas janelas | | |
| 6. Google Drive | | |
| 7. RTX 5070 | | |
| GB livres no início e no fim | | |

Uma falha não estraga o resto: pare naquela etapa, copie a mensagem e siga para a próxima que não depende dela.

## Se quiser desfazer
Nada disso é automático; você decide.
- **Studio:** Aplicativos instalados, no Windows. Seus projetos ficam.
- **RTX:** a pasta `ReverseForge` do seu usuário tem o ambiente da placa (`venv`) e os modelos (`models`); o deste roteiro é `venv-texturas`. Ela também tem a lista de projetos, as contas do Studio (`agents`) e o que mais você instalou, então não apague a pasta inteira.
- **Drive:** as pastas dos pilotos podem ir para a lixeira pelo site do Drive. `drive-disconnect --allow-network` desconecta sem apagar nada.
