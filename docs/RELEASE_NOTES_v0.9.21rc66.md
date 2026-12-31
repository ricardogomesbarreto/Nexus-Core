# NEXUS CORE 0.9.21rc66

A memória explícita, as notas, os cartões de estudo, a base de conhecimento e os eventos do sistema podem recuperar uma conexão PostgreSQL encerrada na próxima operação. A conexão usa as configurações originais e o mesmo prazo. O encerramento solicitado pelo usuário permanece definitivo até uma nova inicialização.

A operação que detecta a queda pode falhar. O CORE não repete transações automaticamente. Se a conexão cair na confirmação de uma gravação, consulte o registro antes de repetir a ação. Uma falha ao desfazer a transação não substitui o erro original.

O transporte local trata interrupções HTTP em consultas de modelos e respostas de texto. A próxima solicitação abre uma nova conexão. O CORE não reinicia serviços do sistema, não envia de novo a pergunta interrompida e não passa a salvar conversas automaticamente.
