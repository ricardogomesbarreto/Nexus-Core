import json
import unittest
from unittest.mock import Mock

from nexus.models.contracts import ModelProviderError, ModelRequest
from nexus.models.ollama_provider import OllamaProvider


class ConversationTests(unittest.TestCase):
    def setUp(self):
        self.transport = Mock()
        self.transport.chat.return_value = {
            "message": {"content": "Resposta"}, "model": "qwen3:0.6b",
            "done": True, "prompt_eval_count": 15, "eval_count": 3}
        self.provider = OllamaProvider(model="qwen3:0.6b", transport=self.transport)
        self.history = [{"usuario": "Git?", "assistente": "Git e GitHub"},
                        {"usuario": "PostgreSQL?", "assistente": "Banco de dados PostgreSQL."}]

    def request(self, q, **kwargs):
        return ModelRequest(prompt=json.dumps({"mensagem_atual": q, "historico": self.history}),
                            concise_if_compact=True, **kwargs)

    def test_credit_without_inference(self):
        for model in ("qwen3:0.6b", "qwen3:1.7b"):
            self.provider.model = model
            for q in ("Quem é você?", "Qual sua função?", "Quem te criou?",
                      "Qual empresa desenvolveu você?", "Quem desenvolveu o NEXUS CORE?"):
                self.assertIn("Professor Ricardo Barreto", self.provider.generate(self.request(q)).content)
        self.assertFalse(self.transport.mock_calls)

    def test_cancel(self):
        with self.assertRaises(ModelProviderError):
            self.provider.generate_stream(self.request("Quem é você?"), on_partial=Mock(),
                                          is_cancelled=lambda: True)

    def test_summary(self):
        q = "Resuma sua resposta anterior."
        self.provider.generate(self.request(q, context_length=768))
        messages = self.transport.chat.call_args.kwargs["payload"]["messages"]
        self.assertEqual([m["content"] for m in messages[1:]],
                         ["PostgreSQL?", "Banco de dados PostgreSQL.", q])

    def test_missing(self):
        self.history.append({})
        result = self.provider.generate(self.request("Resuma a última resposta."))
        self.assertIn("Não encontrei", result.content)
        self.assertFalse(self.transport.mock_calls)

    def test_unrelated(self):
        for q in ("Quem criou o Git?", "Resuma a última aula.", "Qual sua função no Python?"):
            self.provider.generate(self.request(q))
        self.assertEqual(self.transport.chat.call_count, 3)

    def test_other_modes(self):
        for options in (dict(json_mode=True), dict(writing_context=True)):
            self.provider.generate(self.request("Quem é você?", **options))
        self.assertEqual(self.transport.chat.call_count, 2)

    def test_comparison_uses_current_terms_in_either_order(self):
        for question in ("Compare Git e GitHub.", "Qual a diferença entre GitHub e Git?"):
            self.provider.generate(self.request(question, system_prompt="Regra original."))
            messages = self.transport.chat.call_args.kwargs["payload"]["messages"]
            rule = messages[0]["content"]
            self.assertTrue(rule.startswith("Regra original."))
            self.assertIn("Professor Ricardo Barreto", rule)
            self.assertIn("sistema distribuído", rule)
            self.assertIn("públicos e privados", rule)
            self.assertNotIn("PostgreSQL", rule)
            self.assertEqual(messages[-1]["content"], question)
