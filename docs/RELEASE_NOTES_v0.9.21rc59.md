# NEXUS CORE 0.9.21rc59

Digite os comandos no chat com a fila vazia. O atalho /memória também funciona. A ajuda e a busca em conversas dispensam o PostgreSQL.

| Comando | Comportamento |
| --- | --- |
| /memoria | Exibe a ajuda |
| /memoria conversas programacao web | Procura todos os termos na pergunta e na resposta, sem distinguir acentos ou maiúsculas. Mostra até cinco pares recentes, sem repetições |
| /memoria guardar Prefiro exemplos de redes | Registra uma preferência por 90 dias no PostgreSQL local e informa o ID |
| /memoria listar | Mostra até oito registros ativos, começando pelos mais recentes |
| /memoria buscar redes | Busca uma sequência literal no PostgreSQL e mostra até oito resultados |
| /memoria corrigir 4 Prefiro exemplos de Linux | Substitui o registro 4 em uma transação. O novo ID mantém a expiração original |
| /memoria usar 5 Explique o DNS | Envia a preferência 5 e a pergunta ao modelo local com execução de ferramentas desabilitada |
| /memoria apagar 5 | Exclui o registro 5 após confirmação |

Substitua os IDs pelos números informados no seu chat. O limite de cada memória é de 1.200 caracteres. A conexão usa a configuração local do PostgreSQL do CORE. A operação de guardar exige um pedido explícito. Evite registrar senhas ou chaves.

A busca usa a sessão atual e, se habilitado, o arquivo local de histórico. Desativar o arquivo interrompe a leitura adicional do disco. Os turnos já carregados continuam na sessão até a limpeza do contexto. Apagar uma memória do banco não remove mensagens antigas da tela ou do arquivo de conversas.

Os resultados dos comandos aparecem na tela sem reprodução de voz e sem inclusão automática no histórico do modelo. O comando usar vale para uma pergunta e exige confirmação, assim como corrigir e apagar. Não há treinamento dos pesos do modelo.

A validação com interface gráfica, Ollama real e carga prolongada de 4 GB permanece pendente.
