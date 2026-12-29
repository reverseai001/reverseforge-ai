# Configuração das credenciais e do Google Drive

Passos para o dono do projeto. A ordem dos testes no seu computador, com o espaço que cada um usa, está em [TESTES_REAIS.md](TESTES_REAIS.md). Nada aqui exige pagamento. Não faça upgrade da conta Google Cloud e não vincule uma conta de faturamento.

**Nunca cole uma chave no chat, em uma issue, em um arquivo do projeto ou na linha de comando.** Os comandos abaixo pedem a chave sem mostrá-la e a guardam no Gerenciador de Credenciais do Windows ou no chaveiro do Linux. Sem um desses dois, nada é salvo.

No Windows, abra o PowerShell na pasta do ReverseForge. `python -m reverseforge.cli credential-list` mostra o que já está salvo, sem os valores.

## 0. ReverseForge Studio (a janela)
**Ainda em revisão:** o instalador só foi testado em um Windows de servidor na nuvem, não em um Windows 11 comum. Ele ainda não está publicado; por enquanto é gerado a partir do código:
1. Instale [Python 3.13](https://www.python.org/downloads/), [Node.js](https://nodejs.org/) e [Rust](https://rustup.rs/). O Rust pede as ferramentas de C++ da Microsoft; aceite.
2. No PowerShell, na pasta do ReverseForge:
```powershell
python studio/build-engine.py
cd studio
npx @tauri-apps/cli@2 build
```
3. Abra o arquivo que termina em `-setup.exe` em `studio\src-tauri\target\release\bundle\nsis`. Ele instala só para o seu usuário, sem administrador. O programa não tem assinatura digital, então o SmartScreen avisa; continue só com um arquivo que você mesmo gerou.
4. Em **Configurações → Preparar este computador**, escolha a tarefa. O assistente mostra o que já existe, oferece um ambiente Python que você já tenha e só baixa o resto depois da sua aprovação. Veja [FERRAMENTAS.md](FERRAMENTAS.md).

O Studio traz o próprio Python. Para remover, use **Aplicativos instalados** no Windows; seus projetos não são apagados.

## Preparação
Você precisa do Windows com Python 3.11 ou mais novo e do Git. O Drive e as credenciais não exigem nenhum outro pacote.
```powershell
git clone https://github.com/reverseai001/reverseforge-ai.git
cd reverseforge-ai
python --version
python -m reverseforge.cli credential-list
```
Se já tem a pasta, use `git pull` na `main`. O último comando deve mostrar `Windows Credential Manager`.

## 1. Google Drive
### No console do Google (uma vez)
1. Em [console.cloud.google.com](https://console.cloud.google.com), escolha o projeto do ReverseForge e ative a **Google Drive API**. Se o console oferecer o "Scaled Tier" do Drive, recuse.
2. Em **Google Auth platform > Data Access**, use só o escopo `https://www.googleapis.com/auth/drive.file`. O Google o classifica como não sensível.
3. Em **Google Auth platform > Clients > Create Client**, escolha **Desktop app** e baixe o JSON. Guarde-o fora da pasta do ReverseForge.
4. Em **Audience**, veja o status de publicação. Com "Testing", inclua sua conta em "Test users"; o acesso termina a cada 7 dias. Com "In production", isso não acontece, e o Google pode mostrar um aviso de app não verificado.

### Pelo Studio (4.6.0)
Em **Armazenamento > Conectar ao Google Drive**, escolha o JSON e se quer usar uma pasta sua ou uma pasta nova. O navegador abre a página do Google. Depois, em **Enviar ou restaurar**, marque os arquivos, confira a lista e aprove. Dá para pausar; fechar o Studio também pausa, e **Continuar** segue de onde parou. **Restaurar** traz de volta só o que falta neste computador e não substitui nada. Os comandos abaixo continuam funcionando.

### Por comando
```powershell
python -m reverseforge.cli drive-connect --client-file C:\caminho\client_secret.json --folder "LINK_DA_PASTA" --allow-network
```
1. O navegador abre o login do Google. Confira se a permissão pedida fala só dos arquivos que você usar com o app.
2. No seletor, marque a pasta **ReverseForge AI** e confirme.
3. O programa grava, lê e apaga um arquivo pequeno para confirmar que consegue trabalhar na pasta. Só então salva a conexão.

Se o Google não permitir, nada é salvo e o comando explica. A alternativa é repetir com `--own-folder` no lugar de `--folder`: o app cria uma pasta própria chamada ReverseForge. Ele nunca troca sozinho.

Depois de conectar, apague o JSON baixado: ele não é mais necessário. Para sair, use `drive-disconnect --allow-network`; os arquivos no Drive ficam.

### Teste real
```powershell
python -m reverseforge.cli drive-status --allow-network
python scripts\drive-pilot.py --mib 40 --authorized
```
O piloto usa dados aleatórios, não arquivos seus. Ele confere:

| Item | Como |
| --- | --- |
| Upload | envia a primeira parte e pausa |
| Retomada | continua sem reenviar essa parte |
| Integridade | compara o SHA-256 calculado pelo Google com o local |
| Download | pausa, continua e compara todos os bytes |
| Cache | apaga a cópia baixada só depois de conferir a do Drive; o original fica |

Ele também confirma que a subpasta do projeto ficou dentro da pasta que você escolheu, com o manifesto. No fim aparece `DRIVE_OK`, e a pasta do piloto continua no Drive. Apague-a quando quiser, ou acrescente `--trash-pilot-folder` para que ela vá para a lixeira. A saída não contém chaves, nomes de pastas suas nem links: pode copiá-la no chat para registrar o resultado. Para testar uma queda real, execute um `transfer-run` com um arquivo grande, desligue a rede no meio e repita o mesmo comando depois.

### O que pode ir para o Drive
Conectar o Drive não envia nada. Cada projeto começa como **só neste computador**. Para enviar arquivos, mude a política em **Armazenamento** no Studio, ou com `project-mode PASTA --storage manual`. Antes de cada envio aparece a lista exata. Nada é apagado sozinho, nem no computador nem no Drive. Quando o espaço reservado acaba, as tarefas pausam. Detalhes em [STORAGE.md](STORAGE.md).

### Se algo der errado
| Mensagem | O que fazer |
| --- | --- |
| `Use the JSON file of an OAuth client of the type Desktop app` | O cliente é de outro tipo. Crie um do tipo **Desktop app** |
| O Google mostra "access denied" antes do seletor | Com "Testing", inclua sua conta em **Audience > Test users** |
| `The Google Drive API is not enabled` | Ative a Google Drive API no mesmo projeto do cliente |
| `Select exactly the folder` | Marque só a pasta ReverseForge AI no seletor. Nada foi salvo |
| `Selecting the folder was not enough` | O Google não deixou gravar ali. Decida se quer repetir com `--own-folder` |
| `No sign-in arrived in time` | Passaram 5 minutos. Repita o comando |
| `Google no longer accepts this sign-in` | O acesso expirou ou foi removido. Repita o `drive-connect` |
| `The service could not be reached` | Veja se um antivírus ou proxy intercepta a conexão. Não desative a verificação |

## 1b. Workers no seu computador e na nuvem
Faça isto só depois do `DRIVE_OK`.

1. Instale o worker. O primeiro comando só mostra o que seria baixado; o segundo instala em `C:\Users\VOCE\ReverseForge`, sem administrador e sem serviço:
```powershell
python scripts\setup-worker.py
python scripts\setup-worker.py --authorized
```
   Se o seu nome de usuário do Windows tiver acento, acrescente `--into C:\ReverseForge` aos dois comandos: o Ghidra não funciona com o Java em uma pasta com acento. Seus projetos podem ficar em qualquer pasta.
2. Teste a fila compartilhada com um texto criado na hora. No fim aparece `SHARED_OK`, e a pasta do teste continua no Drive (use `--trash-pilot-folder` para mandá-la para a lixeira):
```powershell
python scripts\shared-pilot.py --authorized
```
3. Google Cloud: o comando abaixo **só imprime** a lista de recursos, a estimativa e os comandos. Nada é criado. Leia a lista e só siga se concordar com ela.
```powershell
python scripts\gcp-plan.py --cloud-project SEU_PROJETO --project ID_DO_PROJETO --commit COMMIT_DA_MAIN
```
   Para criar de verdade, com a sua aprovação e sem copiar comandos, siga [CLOUD.md](CLOUD.md) ou use a página Workers do Studio.

Detalhes em [WORKERS.md](WORKERS.md). Para uso depois de 7 dias, o app OAuth precisa estar "In production".

## 1c. Teste da RTX 5070 (texturas)
Precisa de um driver NVIDIA atual e de cerca de 16 GB livres no SSD durante a instalação; depois ficam ocupados cerca de 7 GB. O primeiro comando só mostra o que seria baixado.
```powershell
python scripts\setup-worker.py --no-ghidra --upscale gpu
python scripts\setup-worker.py --no-ghidra --upscale gpu --authorized
$env:REVERSEFORGE_MODELS = "$HOME\ReverseForge\models"
& "$HOME\ReverseForge\venv\Scripts\python.exe" scripts\verify-upscale.py --device gpu --authorized
```
O teste usa só uma imagem criada na hora. Ele mede tempo e memória, compara a placa com o processador, testa `fp16` e força uma falta de memória para conferir a recuperação. No fim aparece `UPSCALE_OK (gpu)`. A saída não contém nomes de arquivos nem do usuário: pode copiá-la no chat.

## 2. Chaves de serviços
**Na janela (4.6.0):** **Configurações > Integrações e APIs** mostra cada serviço, para que serve a chave e a página oficial onde ela é criada. Lá você adiciona, testa, troca e remove. Os comandos abaixo fazem o mesmo. Todas são opcionais.

| Serviço | Nome no comando | Para que serve hoje |
| --- | --- | --- |
| GitHub | `github` | mais pesquisas por minuto, só no que é público |
| Nexus Mods | `nexus` | mostra o limite da conta; a pesquisa não precisa dela |
| CurseForge | `curseforge` | inclui o site na pesquisa de mods |
| mod.io | `modio` | inclui o site na pesquisa de mods |
| Steam Workshop | `steam` | inclui a Workshop na pesquisa de mods |
| Gemini | `gemini` | só para programas que você inicia com `credential-pipe` |

### Gemini (nível gratuito)
1. Crie a chave no [Google AI Studio](https://aistudio.google.com/apikey) em um projeto **sem faturamento**.
2. Salve e confira:
```powershell
python -m reverseforge.cli credential-set gemini
python -m reverseforge.cli credential-check gemini --allow-network
```
A conferência só lista modelos e não gera texto. O programa não consegue ver se o projeto tem faturamento; confira isso no AI Studio.

No nível gratuito, [o Google usa o conteúdo enviado e pessoas podem lê-lo](https://ai.google.dev/gemini-api/terms). Não envie arquivos privados. Nenhuma função do ReverseForge usa essa chave ainda.

### Nexus Mods
1. Copie a chave pessoal na página de API da sua conta no Nexus.
2. Use `credential-set nexus` e `credential-check nexus --allow-network`.

A pesquisa de mods **não precisa da chave** desde a versão 3.9.0: ela usa a busca pública do próprio site, e a chave não é enviada. A chave guardada fica para funções futuras que a exijam.

### GitHub
1. Em **Settings > Developer settings > Fine-grained tokens**, crie um token com acesso só a repositórios públicos (**Public repositories**) e validade curta.
2. Não marque outras permissões.
3. Use `credential-set github` e `credential-check github --allow-network`.

Tokens clássicos (`ghp_`) são recusados, porque alcançam todos os repositórios. O Studio usa o token só para pesquisar e ler o que é público.

## Se uma chave vazar
Revogue primeiro no site do serviço e depois use `credential-delete NOME`. Para o Drive, remova o app em [myaccount.google.com/connections](https://myaccount.google.com/connections).
