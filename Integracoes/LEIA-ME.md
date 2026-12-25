# Outras IAs no Hyperdive

Abra **+ → Inteligência artificial** e escolha um modelo. A escolha vale até fechar o aplicativo. O Hyperdive inicia com o plano ChatGPT e GPT-6.1 Terra.

**Ollama** usa o modelo local qwen3.5:2b. Abra o Ollama no Windows antes de selecionar esse perfil.

Para adicionar outra IA com visão compatível com Chat Completions, copie **provedor.json.exemplo** para um arquivo terminado em **.json** nesta pasta. Preencha o nome, o modelo e o endereço completo. Use HTTPS para serviços externos. Se o serviço exigir chave, guarde o valor em uma variável do Windows com prefixo HYPERDIVE_ e use só o nome da variável em key_env. Reabra o Hyperdive após criar a variável.

O menu relê os arquivos ao abrir. Confira o servidor antes de selecionar. O provedor escolhido recebe o pedido, a imagem e as ações recentes quando a tarefa exige interpretação. O serviço pode cobrar pelo uso. Para controlar o PC, o modelo precisa devolver ações em JSON conforme as instruções enviadas pelo Hyperdive. Esc interrompe o controle e descarta respostas pendentes. F2 mostra o último resultado.
