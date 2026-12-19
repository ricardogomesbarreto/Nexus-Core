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
