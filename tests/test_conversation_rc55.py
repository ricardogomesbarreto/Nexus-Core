from unittest.mock import Mock

import pytest

from nexus.agent import AgentPlanner
from nexus.agent.grounding import unsupported_receipt
from nexus.desktop.conversation import ChatSession
from nexus.desktop.exact_answers import exact_answer
from nexus.models.contracts import ModelResponse


@pytest.mark.parametrize("message,expected", [
    ('Quantas palavras há em “olá,  mundo!”?', '2'),
    ('Conte as palavras: "abra o navegador"', '3'),
    ('Leia "a b   c". Quantos termos separados por espaços existem entre aspas?', '3'),
    ('Quantas palavras tem ""?', '0'),
    ('Bia escreveu 12 linhas e André escreveu 8 linhas. Quem escreveu mais?', 'Bia. A diferença é de 4.'),
    ('Luís tem 10 moedas, Rosa tem 18. Quem tem menos e por quantas?', 'Luís. A diferença é de 8.'),
    ('Zeca fez 6 pontos e Lia fez 6. Quem fez mais?', 'Empate entre Zeca e Lia. A diferença é zero.'),
])
def test_local_answers_never_dispatch_tools(message, expected):
    agent = Mock()
    session = ChatSession(agent)
    assert session.ask(message).text == expected
    assert session.history[-1] == (message, expected)
    agent.run.assert_not_called()


@pytest.mark.parametrize("message", [
    'Quantas palavras há em "a" e "b"?',
    'Conte as palavras "um dois" e abra o navegador.',
    'Conte as palavras "sem fechamento',
    'Ana fez 3 pontos e Bruno fez 4 gols. Quem fez mais?',
    'André tem 5 livros e André tem 2. Quem tem mais?',
    'Rosa tem 8 livros e Bia comprou 5. Quem tem mais?',
])
def test_ambiguous_input_does_not_get_an_exact_answer(message):
    assert exact_answer(message) is None


def test_schedule_request_does_not_create_a_receipt_or_invoke_a_tool():
    agent = Mock()
    session = ChatSession(agent)
    for msg in ('Agende uma consulta amanhã', 'Por favor, marque a entrevista para quarta.'):
        reply = session.ask(msg)
        assert 'Não fiz nenhum agendamento' in reply.text
    agent.run.assert_not_called()


@pytest.mark.parametrize('claim', [
    'Pronto! Já enviei o e-mail.', 'A consulta foi marcada para terça.',
    'Eu apaguei o arquivo.', 'Salvei os dados.', '**Agendei** a consulta.',
])
def test_no_unverified_receipt_in_preview_or_history(claim):
    router, executor = Mock(), Mock()
    def stream(request, on_partial, is_cancelled):
        on_partial(claim)
        return ModelResponse(claim, 'fake', True, 1, 1)
    router.generate_stream.side_effect = stream
    agent = AgentPlanner(router, executor.registry, executor)
    session = ChatSession(agent)
    preview = []
    result = session.ask('O que aconteceu?', on_partial=preview.append)
    assert result.outcome.error_code == 'UNVERIFIED_ACTION'
    assert not preview and not session.history
    executor.execute.assert_not_called()


@pytest.mark.parametrize('text', ['Não enviei nada.', 'Como enviar um arquivo?', 'Ele disse “enviei”.'])
def test_negations_questions_and_quotes(text):
    assert not unsupported_receipt(text)
