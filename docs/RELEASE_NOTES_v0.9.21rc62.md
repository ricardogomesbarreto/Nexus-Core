# NEXUS CORE 0.9.21rc62

O desktop consulta a fila de respostas concluídas a cada 16 ms enquanto houver uma pergunta pendente. Essa verificação não chama o modelo. O ciclo geral continua a cada 80 ms. A ordem de envio, o limite de oito perguntas em espera, a confirmação de ações e o bloqueio de ferramentas nos pedidos enfileirados foram mantidos. O temporizador termina quando a fila esvazia, é cancelada ou a janela fecha.

O processamento local reduz a imagem antes de aplicar a orientação EXIF. Imagens RGB opacas dispensam conversões adicionais. As capturas do portal ainda descartam pixels invisíveis e rejeitam imagens totalmente pretas. Os metadados são removidos antes da codificação.

A redução de alocações na leitura de imagens não garante um pico menor do ambiente inteiro. O tempo de geração do modelo e a duração da fala continuam a influenciar a espera na fila. A validação com câmera e microfone físicos permanece pendente.
