# NEXUS CORE 0.9.21rc63

O cancelamento das respostas incrementais de texto e visão agora interrompe leituras bloqueadas na conexão HTTP local. O CORE acompanha cada conexão após o estabelecimento e verifica a solicitação de cancelamento e o prazo global a cada 50 ms. Esse intervalo não é uma garantia de latência.

O monitor encerra apenas a conexão da solicitação afetada e termina antes da saída do transporte. As demais solicitações mantêm suas conexões. A tela preserva o histórico e as regras da fila já existentes.

Os testes usam um servidor HTTP local controlado para simular espera antes dos cabeçalhos, resposta incompleta, cancelamento concorrente e retomada. A interrupção não desfaz ações já executadas nem garante a descarga imediata do modelo pelo Ollama. Conexão inicial, consultas sem transmissão incremental e dispositivos físicos têm mecanismos próprios de espera.

A interface realiza a coleta completa antes da primeira tarefa, antes da próxima tarefa após eventos de destruição de componentes e ao encerrar a janela. Entre essas operações, a coleta explícita percorre apenas a geração jovem. A coleta automática do Python continua ativa.
