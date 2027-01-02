# NEXUS CORE 0.9.21rc68

Em instalações novas, o histórico fica desligado até a pessoa marcar **Salvar conversas**. A atualização mantém as preferências já gravadas, inclusive quando o salvamento estava ativo. Desmarcar a opção interrompe novos salvamentos e preserva o arquivo anterior. Se a autorização mudar enquanto o modelo gera uma resposta, essa troca não entra no arquivo.

Em **Recursos → Limite do histórico local**, escolha entre 6 e 200 pares de pergunta e resposta. Reduzir o limite exige confirmação e remove as trocas mais antigas do arquivo. A janela atual mantém o texto exibido. **Apagar histórico** exclui o arquivo, inclusive seu limite personalizado, e limpa o contexto da conversa. O limite padrão é 200.

O CORE recupera até seis trocas na abertura quando o salvamento está ativo. Cada lado de uma troca ocupa até 1.200 caracteres. O arquivo local permanece em texto simples com acesso privado da conta e limite de 650.000 bytes. Uma falha de leitura não autoriza sobrescrever um histórico danificado.

As memórias explícitas do PostgreSQL continuam separadas deste arquivo. Retomar uma conversa não treina o modelo.
