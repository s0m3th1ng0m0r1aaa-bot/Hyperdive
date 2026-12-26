# Hyperdive 1.3.1

Assistente flutuante para Windows que usa visão, teclado, mouse e busca local para executar tarefas em linguagem natural.

**Novo no [Hypervision](#hypervision)** — diga `Quando aparecer “Download concluído”, abra a pasta Downloads`. Confira a condição e a tarefa, depois clique em **Observar e agir**. O Hyperdive espera em silêncio e executa o pedido uma vez.

O modelo pode procurar aplicativos, janelas, documentos, pastas e controles fora da área visível. Quando uma busca falha, ele pode alterar o termo ou a pasta e conferir a janela aberta. Pedidos simples também têm atalhos locais.

## Instalação no Windows

Este guia usa Windows de 64 bits, Python 3.11 e uma conta do ChatGPT com acesso ao Codex. A versão 1.3 solicita o modelo `gpt-6.1-terra`. O acesso depende da conta. Para usar outro provedor visual, consulte [Integrações](Integracoes/LEIA-ME.md).

### 1. Baixe o Hyperdive e o Python

1. [Baixe o Hyperdive 1.3.1 em ZIP](https://github.com/s0m3th1ng0m0r1aaa-bot/Hyperdive/archive/refs/tags/v1.3.1.zip) e use **Extrair tudo** no Explorador.
2. Instale o [Python 3.11 para Windows](https://www.python.org/downloads/release/python-3119/) pelo **Windows installer (64-bit)**. Mantenha o Python Launcher selecionado.
3. Entre na pasta extraída que contém `painel.py` e `requirements.txt`. Clique na barra de endereço do Explorador, digite `powershell` e pressione Enter.
4. Execute os comandos abaixo, um por vez. O primeiro deve mostrar `Python 3.11.x`.

```powershell
py -3.11 --version
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

### 2. Instale o Codex CLI

O Hyperdive usa o executável do Codex para acessar o ChatGPT. Se já instalou o Codex CLI, pule para a verificação abaixo.

O comando a seguir baixa e executa o [instalador oficial para Windows](https://github.com/openai/codex#installation) da OpenAI. Execute no PowerShell.

```powershell
powershell -ExecutionPolicy ByPass -c "irm https://chatgpt.com/codex/install.ps1 | iex"
```

Feche o PowerShell e abra outro na mesma pasta do projeto. Verifique a instalação.

```powershell
codex.exe --version
```

Se aparecer o número da versão, prossiga. Se o Windows não encontrar o executável, veja a seção de problemas comuns abaixo.

### 3. Conecte sua conta do ChatGPT

1. No PowerShell, execute `codex.exe login`.
2. No navegador, escolha **Entrar com o ChatGPT** ou **Sign in with ChatGPT**. Selecione a conta desejada e conclua o login oficial.
3. Volte ao PowerShell e execute `codex.exe login status`. A mensagem esperada é `Logged in using ChatGPT`.

Esse fluxo usa a sessão do Codex. Você não precisa colar senha, token ou chave de API no Hyperdive. Consulte o [guia de autenticação da OpenAI](https://developers.openai.com/codex/auth/) se o navegador não abrir.

### 4. Abra o Hyperdive e confira a conexão

```powershell
.\.venv\Scripts\python.exe painel.py
```

Na barra flutuante, clique em **+ → Conta do ChatGPT**. A mensagem **GPT-6.1 Terra · Conectado** confirma o login. Se o aplicativo oferecer **Entrar**, você também pode concluir o login por ali.

Para abrir o Hyperdive nas próximas vezes, basta repetir o comando desta etapa na pasta do projeto.

### 5. Teste se o modelo responde

O login confirma a conta. Para verificar se o modelo consegue interpretar uma imagem, faça este teste com um monitor sem dados pessoais.

1. Abra uma nova janela do Bloco de Notas e digite **Girassol 482**.
2. Com o texto visível, clique na barra do Hyperdive e envie `? Qual palavra e número aparecem no documento?`.
3. Confira se a resposta contém **Girassol 482**. O prefixo `?` permite testar a leitura sem executar ações.
4. Para testar a busca, envie `Quero fazer contas no aplicativo que vem com o Windows. Deixe-o pronto para uso.` Confira se a Calculadora fica em primeiro plano. Use **Esc** para parar e **F2** para consultar o último resultado.

### Problemas comuns

| Sintoma | Como resolver |
| --- | --- |
| O Windows não reconhece `py` | Reabra o PowerShell após instalar o Python. Se persistir, habilite o Python Launcher no instalador. |
| O PowerShell não encontra `requirements.txt` | Abra o terminal na pasta que contém `painel.py`. Confira com `Get-ChildItem`. |
| `codex.exe` não foi encontrado | Execute `Test-Path "$env:LOCALAPPDATA\Programs\OpenAI\Codex\bin\codex.exe"`. Se retornar `True`, o Hyperdive consegue usar essa instalação diretamente. Use **+ → Conta do ChatGPT → Entrar**. Se retornar `False`, refaça a etapa 2 e verifique com `where.exe codex.exe`. |
| O login está ativo, mas o modelo não responde | Confira a conexão, a disponibilidade de `gpt-6.1-terra` e os limites da conta. Para testar outro modelo visual, use **+ → Inteligência artificial**. |

## Uso

Digite um objetivo na barra, como “Encontre o texto mais recente do projeto em Downloads e abra”. Para perguntar sobre a tela sem executar ações, comece com `? `. Pressione **Esc** para interromper o controle.

O assistente pode clicar e digitar sem confirmação a cada etapa. Acompanhe a execução. Imagens do monitor inteiro, nomes, datas e partes dos caminhos dos resultados podem ser enviados ao provedor selecionado. Feche conteúdo privado antes de iniciar. A busca tem limites de tempo, formatos e diretórios. Verifique o destino antes de continuar uma tarefa sensível.

O Hyperdive lê o monitor inteiro onde está a janela ativa. A transmissão WebRTC em H.264 ocorre no PC. O GPT recebe imagens selecionadas para tomar decisões. O menu **+** permite conferir o monitor e alternar entre vídeo e captura direta.

**Ctrl + Alt + J** permite ajustar o pedido durante a execução.

## Hypervision

Para executar uma tarefa quando algo acontecer, digite o pedido na barra. O Hypervision separa a condição e a ação para você conferir. Também é possível preencher os dois campos em **+ → Hypervision**.

| Pedido | O que acontece |
| --- | --- |
| `Quando aparecer “Download concluído”, abra a pasta Downloads` | Procura o texto e inicia a abertura da pasta. |
| `Assim que o botão ficar verde, clique em Continuar` | A IA verifica a cena. O controlador localiza o botão na tela atual. |
| `Quando o jogo fechar, abra a calculadora` | Acompanha o processo selecionado até ele sair, inclusive em um fechamento normal. |
| `Quando o jogo crashar, abra o Bloco de Notas` | Exige registro de falha do processo no Windows. Um código de saída isolado não basta. |

Clique em **Observar e agir** para executar a tarefa **uma vez**, na primeira detecção, mesmo que a condição já esteja presente. Não é preciso confirmar de novo quando o evento ocorrer. Deixe a ação vazia e clique em **Observar** para receber só o aviso.

Com uma ação, a condição visual é procurada no monitor inteiro por padrão. Se marcar até três janelas, só elas podem disparar a tarefa. A janela onde o evento apareceu pode ser restaurada para receber a ação. O controlador volta a ler o monitor inteiro ao trabalhar e pode enviar a tela ao provedor escolhido. No modo de aviso, a leitura do monitor continua junto com as janelas marcadas. Para acompanhar a saída de um processo, marque primeiro o programa desejado.

- **Texto entre aspas** usa OCR local e rótulos de acessibilidade. Janelas minimizadas podem parar de desenhar. A observação depende do que o programa continuar fornecendo.
- **Cenas** usam o provedor selecionado. Quando a imagem muda, ele recebe uma composição do monitor e das janelas disponíveis, no máximo uma consulta a cada 12 segundos. Eventos muito breves podem passar entre amostras.
- **Crash** pode ser solicitado com “Acompanhe a GPU até o jogo fechar”. Marque primeiro o executável do jogo. O Hypervision registra em memória até 90 amostras de uso de GPU e RAM, códigos de erro visuais recentes e o código de saída. Ao encerrar, cruza esses sinais com os registros do Windows. A análise opcional envia o resumo técnico à IA. Os contadores do sistema aparecem separados dos atribuídos ao processo.

Durante a espera, o Hypervision mantém mouse e teclado livres. O quadrado da barra cancela a observação ou a tarefa. **Ctrl + Alt + J** traz a barra para frente. Durante a execução, **Esc** interrompe o controle. Use **F2** com a barra em foco para conferir a detecção e o resultado da tarefa.

## Controle

Em **+ → Mouse e teclado virtuais**, o ponteiro do Hyperdive aponta e envia cliques e caracteres à janela escolhida. Atalhos com modificadores podem usar o teclado do sistema. Aplicativos com entrada exclusiva ou privilégios elevados podem recusar mensagens virtuais. Desmarque a opção para usar o ponteiro físico. **Esc** cancela o controle e **Ctrl + Alt + J** permite ajustar o pedido.

## Testes do controlador

```powershell
.\.venv\Scripts\python.exe -m unittest discover -p "test_*.py"
```
