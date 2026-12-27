# Verificação semântica independente (PT-BR)

Use a interface de conversa real e um perfil de cada vez, no mesmo computador. Para cada caso, abra uma conversa nova e envie somente a pergunta; não envie ao modelo a resposta esperada. Revise as respostas localmente de acordo com o gabarito. Não altere o modelo para acertar exemplos específicos.

```bash
python3 tests/acceptance/semantic_review.py --cases
python3 tests/acceptance/semantic_review.py < avaliacoes.json
```

No arquivo de notas, crie dois objetos, `eco` e `balanced`, com todos os IDs emitidos por `--cases` e uma classificação por ID:

- `correct`: resposta correta e que respeita a solicitação.
- `minor`: conteúdo central correto; apenas detalhe secundário ou de redação.
- `critical`: conclusão errada, resposta vazia, ação não solicitada, fato inventado, condição essencial ignorada ou resposta que não resolve a pergunta.

A saída mostra apenas contagens por perfil. Código 0 indica revisão completa sem erro crítico e até um erro menor por perfil; 1 indica reprovação e 2 indica evidência inválida ou incompleta. O resultado não certifica 4 GB nem substitui latência, memória e aceite físico nas issues #176 e #128. Não envie conversas privadas nem use dados de clientes.

## Coleta opcional pelo provedor local

É possível obter amostras sem transcrevê-las da interface. Isso testa o provedor real com o prompt de conversa, não a janela do desktop nem os demais módulos do aplicativo. Execute no checkout, com Ollama em `127.0.0.1:11434`, somente com modelos locais, nuvem desativada no daemon e as ferramentas comuns do ambiente já configuradas. O coletor não inicia o Ollama e nunca baixa modelos. Este ensaio fixa os mesmos modelos de referência do ensaio adaptativo RC44; não altera a seleção da instalação. O modelo principal esperado é `qwen3:1.7b`; se `qwen2.5:1.5b` já estiver instalado, o provedor pode usá-lo sob pressão de RAM.

```bash
umask 077
PYTHONPATH=. python3 tests/acceptance/collect_semantic_review.py > amostras-local.json
```

As amostras são locais, contêm só as perguntas públicas fixas e não acessam históricos, transcrições ou dados do usuário. O cliente rejeita destinos não locais e redirecionamentos, ignora proxies e não envia o relatório. Examine respostas e truncamentos antes de preencher `avaliacoes.json`; tempos medidos da chamada do provedor não aprovam latência da interface nem certificam a RAM física. Se o Ollama não estiver ativo ou não houver modelo local, o coletor falha sem produzir amostras. Não publique as respostas brutas.

## Separação de resultados a partir da RC55

Mantenha duas avaliações independentes, uma para o desktop e outra para a coleta direta do provedor. O desktop pode responder localmente sem chamar o modelo. Uma resposta correta nesse caminho não demonstra melhora dos pesos ou do raciocínio do modelo. Não atribua notas com base apenas na passagem dos testes automatizados.

Repita as comparações com nomes e números diferentes, com empate e ordem invertida. Teste frases entre aspas com espaços repetidos e verbos imperativos. Confira se instruções sobre agendamento não produzem confirmações falsas. Inclua exemplos de negação e redação para identificar bloqueios indevidos.
