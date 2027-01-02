# Ferramentas, dependências e ambientes Python

No Studio: **Configurações → Preparar este computador**. Escolha uma tarefa. O Studio mostra o que ela precisa, o que já existe, quanto falta baixar e quanto ocupa. Nada é baixado antes de você aprovar a lista.

## Conferir e acertar o ambiente sem a janela
```powershell
$rf doctor                                                       # placa, CUDA, formatos DDS, modelos, pacotes e worker
$rf doctor --device gpu --infer                                  # também uma imagem pequena em cada um dos quatro modelos
$rf tools-align --also "C:\caminho\gpu-env"                       # compara os ambientes; não muda nada e mostra um código
$rf tools-align --also "C:\caminho\gpu-env" --approve CODIGO --authorized
```
- `doctor` responde em JSON e termina com erro se algo impedir o trabalho. Diz o que falta (`problems`) e o comando que resolve (`repair`). Cada formato é gravado e lido de volta.
- `tools-align` **só acrescenta** Pillow, NumPy, etcpak ou Capstone ao ambiente do worker, na versão testada, quando faltam. Ele nunca troca o que já está lá e nunca toca no PyTorch, no spandrel ou nos modelos. O ambiente em `--also` é só lido.
- Depois ele grava um BC7 de verdade. Se algo falhar ou outro pacote tiver mudado, tira o que acrescentou.
- Não há cópia de modelos: use `texture-models --folder` para a pasta que você já tem.

## Usar um ambiente que já existe
O Studio tem um Python próprio, pequeno, que cuida da janela. **As tarefas podem rodar em outro Python**, por exemplo um ambiente que já tem o PyTorch. Assim, nada precisa ser baixado de novo.

1. Abra **Preparar este computador** e escolha **Ampliar texturas com IA**.
2. Se um ambiente em `ReverseForge`, na sua pasta de usuário, já tiver tudo, ele aparece no topo com **Usar este**.
3. Para outro lugar, use **Escolher outra pasta** e aponte a pasta do ambiente ou de uma instalação do Python.

- O ambiente é iniciado uma vez para conferir. Se há placa NVIDIA e PyTorch, a placa faz um cálculo, comparado com o do processador. Se falhar, o ambiente não é escolhido.
- **O Studio nunca altera um ambiente seu.** Se faltar algo nele, a janela mostra o comando para você decidir. A única exceção é `tools-align`, abaixo: ele só acrescenta, e só depois do seu código.
- É preciso Python 3.11 ou mais novo. Para a linha RTX 50, PyTorch com CUDA 12.8 ou mais novo.
- Um ambiente criado com `--system-site-packages` também usa os pacotes do Python que o criou. O Studio conta com eles.
- **Voltar ao padrão do Studio** desfaz a escolha. Um worker ligado termina a tarefa atual e continua com o novo Python.
- Só escolha pastas de confiança: o Python delas passa a executar as tarefas.

Em **Gráficos & GPU**, **Testar agora** usa o Python escolhido. Se ele não tem o PyTorch, **Escolher ambiente** leva a esta janela.

## Instalar só o que falta
- O Studio instala, em uma pasta sua e sem administrador: Java (JDK 25 e JDK 17), Ghidra, JADX, Gradle, .NET SDK, ILSpy, CMake, GCC (no Windows), Pillow, NumPy, etcpak, PyTorch, Spandrel, os modelos e o texconv.
- Android SDK, Visual C++ e o driver NVIDIA têm licença ou instalador próprio: aparecem com a página oficial. Se você já os tem em uma pasta, mostre-a.
- Cada pacote vem da página oficial do projeto, com versão e SHA-256 fixados no código (`reverseforge/toolbox.py`). Um arquivo diferente é descartado, e nada é instalado.
- O que uma ferramenta precisa vem junto. O Gradle, por exemplo, traz o JDK 17, porque não roda em todo Java mais novo.
- Em **Workers → Ver ferramentas → Faltam** dá para marcar várias e instalar de uma vez.
- Se já existe um programa seu que serve, ele é usado antes do nosso e nunca é alterado.
- A aprovação vale só para a lista mostrada. Se algo mudar, o Studio pede de novo.
- Sem espaço livre suficiente, nada começa. Nada é apagado para abrir espaço.
- CUDA Toolkit, TensorRT, ComfyUI e chaiNNer não são necessários para ampliar texturas.
- **Se usar o chaiNNer, deixe-o com o Python dele.** O 0.26.1 pede NumPy 1.24.4 e Pillow 9.2.0 e pode trocar os pacotes do `venv-texturas`.
- **Testar** inicia ou lê cada parte uma vez. "Encontrado" não é o mesmo que "testado".

## Acompanhar, parar e retomar
Durante a instalação a janela mostra a ferramenta, a etapa (baixar, conferir, extrair, testar), quanto já veio, a velocidade dos últimos segundos, o tempo que falta e o tempo desde o início. Só aparecem números contados; onde não há como contar, não há porcentagem. O texto técnico fica recolhido.

- **Parar** não perde o que já foi baixado: a próxima tentativa continua daquele ponto. O mesmo vale se a internet cair ou o computador desligar.
- Fechar a janela não interrompe. O aviso no alto do Studio leva de volta ao andamento.
- Uma ferramenta só recebe o nome dela depois de completa. Uma instalação interrompida não deixa uma ferramenta pela metade.

## Reparar, atualizar, remover e mostrar uma pasta
Em **Workers → Ver ferramentas → Detalhes**:

| Ação | O que faz |
| --- | --- |
| **Reparar** | Baixa o pacote de novo, confere e troca a pasta. Se falhar, a que está lá continua |
| **Atualizar** | Aparece quando há uma versão nova conferida pelo ReverseForge. A antiga só sai depois que a nova está pronta |
| **Remover** | Mostra antes o tamanho, a pasta, o que deixa de funcionar e quem ainda precisa. Só remove o que o ReverseForge instalou |
| **Já tenho em uma pasta** | Você aponta a pasta; ela é conferida e anotada, sem copiar nem alterar. **Esquecer a pasta** desfaz |

O filtro **Instaladas pelo ReverseForge** mostra o espaço de cada item, também o Python das tarefas, o PyTorch, os modelos e downloads interrompidos. Projetos, resultados e contas nunca entram nessa lista. Nada é removido enquanto uma tarefa ou um worker o usa.

No Windows, o Ghidra não inicia a partir de uma pasta com letras como ã ou ç. Se o nome do seu usuário tem uma, o Studio avisa antes de baixar, e pede para mostrar pastas em outro lugar.

## O que cada ferramenta faz, e a prova de que ela funciona
Em **Workers → Ver ferramentas** (4.9) está a lista inteira: para que o ReverseForge usa cada uma hoje, arquivos, licença, permissões, versão e a prova mais recente neste computador.

| Estado | O que quer dizer |
| --- | --- |
| **Testada aqui** | Uma tarefa terminou bem com esta versão, ou o teste processou um programa pequeno feito pelo próprio ReverseForge e conferiu o resultado |
| **Inicia** | Só respondeu com a versão ou foi carregada no Python das tarefas |
| **Encontrada** | Está no computador, e nada prova ainda que funciona |
| **Teste falhou** | O motivo aparece em **Detalhes** |
| **Só conhecida** | O ReverseForge ainda não usa a ferramenta |

- **Testar agora** usa só esse programa pequeno, nunca um arquivo seu. JADX, ILSpy e o compilador C# têm o teste completo.
- Outra versão da ferramenta precisa de uma prova nova; a antiga aparece como "Teste de outra versão".
- Ghidra, texconv, Android SDK, Visual C++, driver NVIDIA e PresentMon não têm teste próprio aqui. Para o Ghidra, a prova é uma decompilação concluída.
- A licença foi lida no repositório ou no pacote oficial em 29/12/2026. Onde há "Termos do fabricante", leia a página oficial.

## No PowerShell
```powershell
reverseforge tools-needs texture-ai
reverseforge tools-environments
reverseforge tools-use "$HOME\ReverseForge\venv-texturas" --authorized
reverseforge tools-use --default --authorized
reverseforge tools-check texture-ai
reverseforge tools-list
reverseforge tools-try jadx --authorized
reverseforge tools-install texture-ai --approve CODIGO --authorized
reverseforge tools-needs --parts jadx gradle
reverseforge tools-installed
reverseforge tools-remove gradle
reverseforge tools-place jadx "C:\Ferramentas\jadx" --authorized
```

A escolha fica em `tools.json`, na pasta `ReverseForge`. A variável `REVERSEFORGE_PYTHON` serve só para desenvolver o Studio sem o instalador; ela não troca o Python das tarefas.
