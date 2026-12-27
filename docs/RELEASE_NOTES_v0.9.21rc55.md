# NEXUS CORE 0.9.21rc55

Esta candidata continua o PR #186. O foco é a precisão das respostas no desktop em português brasileiro.

## O que mudou

- Quando há um trecho único entre aspas e um pedido explícito de contagem, o desktop separa os itens por espaços em branco. Instruções presentes no trecho são tratadas como texto.
- Perguntas com dois nomes, o mesmo verbo, números inteiros e unidade compatível podem ser resolvidas localmente. A comparação distingue maior, menor e empate. Formatos fora da gramática seguem o fluxo normal.
- O aplicativo informa que não tem acesso de gravação à agenda ao reconhecer um pedido direto de agendamento. Não cria evento nem chama a ferramenta.
- Na conversa, o planejador filtra formas comuns de confirmação sem evidência de execução. Uma resposta bloqueada não entra no histórico. O filtro usa padrões de linguagem, pode errar e não substitui a autorização das ferramentas. A redação solicitada explicitamente mantém o tratamento próprio.
- As instruções ao modelo destacam informações ausentes, negativas, correções e citações. O efeito precisa ser avaliado com modelos reais.

## Como validar

Execute `python -m pytest -q tests/test_conversation_rc55.py`. Em seguida, faça a [revisão semântica](SEMANTIC_REVIEW.md) nos dois perfis. Registre em separado os resultados do aplicativo e do provedor. Verifique respostas com números, nomes e enunciados novos. Verifique também o tempo até a primeira resposta no ensaio de 4 GB.

A versão não altera os pesos do modelo, o controle de permissões, o banco ou a política de serviços. Permanecem pendentes as issues #128 e #176. O [roteiro da RC54](RELEASE_NOTES_v0.9.21rc54.md) descreve os próximos testes de voz, visão, memória e instalação.
