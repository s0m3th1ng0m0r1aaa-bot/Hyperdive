# Hyperdive 1.1

Assistente flutuante para Windows que usa visão, teclado, mouse e busca local para executar tarefas em linguagem natural.

O modelo pode procurar aplicativos, janelas, documentos, pastas e controles fora da área visível. Quando uma busca falha, ele pode alterar o termo ou a pasta e conferir a janela aberta. Pedidos simples também têm atalhos locais.

## Instalação no Windows

Use Python 3.11 de 64 bits. Na pasta do projeto, execute no PowerShell

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe painel.py
```

Para o provedor padrão, instale o Codex CLI, disponibilize codex.exe no PATH e entre com sua conta. O acesso ao modelo depende da conta. Para configurar outro provedor visual, veja [Integrações](Integracoes/LEIA-ME.md).

## Uso

Digite um objetivo na barra, como “Encontre o texto mais recente do projeto em Downloads e abra”. Para perguntar sobre a janela sem executar ações, comece com `? `. Pressione **Esc** para interromper o controle.

O assistente pode clicar e digitar sem confirmação a cada etapa. Acompanhe a execução. Imagens da janela, nomes, datas e partes dos caminhos dos resultados podem ser enviados ao provedor selecionado. Feche conteúdo privado antes de iniciar. A busca tem limites de tempo, formatos e diretórios. Verifique o destino antes de continuar uma tarefa sensível.

## Testes do controlador

```powershell
.\.venv\Scripts\python.exe test_terra.py
```
