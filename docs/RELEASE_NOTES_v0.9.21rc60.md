# NEXUS CORE 0.9.21rc60

A recuperação automática começa desligada. Digite **/memoria listar** e escolha uma memória pelo número. **/memoria ativar 5** pede confirmação e substitui qualquer autorização anterior. **/memoria estado** consulta a seleção e **/memoria desativar** a encerra. O comando **/memoria usar 5 PERGUNTA** continua disponível para uma única pergunta.

Em perguntas de texto elegíveis, o CORE consulta o ID autorizado no PostgreSQL local. Compara palavras, reconhece algumas preferências de estilo e relaciona profissões docentes a pedidos de aulas e atividades. A seleção é heurística. Respostas locais diretas, voz e ações ficam fora dessa personalização. Memórias removidas ou expiradas perdem a autorização na próxima consulta. A sessão também esquece o ID ao limpar o contexto ou fechar o programa.

O adaptador do Ollama inclui a preferência junto à pergunta, com ferramentas desabilitadas. Respostas personalizadas não entram no histórico de conversa nem no arquivo opcional. A pergunta e a resposta ficam visíveis na tela. Evite usar dados sensíveis. Prefira memórias curtas para modelos com contexto pequeno.

A conversa comum compara respostas com até três turnos recentes. Uma repetição indevida pode gerar uma segunda tentativa sem histórico e sem ferramentas. A comparação aproximada tem limite de 256 palavras e 2.000 caracteres normalizados por resposta. A comparação exata continua disponível para textos maiores.

A validação por testes locais não comprova desempenho com 4 GB ou qualidade das respostas do modelo real. Os limites dos testes de aceitação foram mantidos.
