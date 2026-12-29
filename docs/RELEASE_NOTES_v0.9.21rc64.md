# NEXUS CORE 0.9.21rc64

Quando há perguntas em espera, a interface Linux registra um canal de notificação não bloqueante. A tarefa de conversa envia um byte ao concluir. O Tk consome a resposta no processo normal da fila, sem iniciar inferências em paralelo. A verificação periódica continua disponível se o canal falhar. A janela fecha os descritores após o término das tarefas.

O transporte agrupa os fragmentos já publicados em um único prefixo. Essa alteração reduz os objetos de texto mantidos durante respostas incrementais. O peso dos modelos carregados pelo Ollama continua independente dessa otimização.

Os testes cobrem a liberação do canal, a indisponibilidade de descritores e a integridade de 4.000 fragmentos. Os limites de aceitação de 4 GB permanecem iguais aos da RC63. A homologação em equipamento físico continua pendente.
