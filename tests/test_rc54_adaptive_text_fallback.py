import unittest
from unittest.mock import patch

from nexus.models.contracts import ModelRequest, ModelProviderResourceError
from nexus.models.ollama_provider import OllamaProvider
from nexus.models.resource_budget import ResourceBudget


class LocalTransport:
    def __init__(self):
        self.sizes = {"qwen3:1.7b": 1297 * 1024**2,
                      "qwen3:0.6b": 498 * 1024**2}
        self.queries = []
        self.calls = []

    def model_size(self, model):
        self.queries.append(model)
        return self.sizes.get(model, 0)

    def chat(self, *, payload, timeout):
        self.calls.append(payload)
        return {"model": payload["model"], "message": {"content": "Resposta"},
                "done": True, "prompt_eval_count": 5, "eval_count": 2}


class AdaptiveTextFallbackTests(unittest.TestCase):
    def setUp(self):
        self.transport = LocalTransport()
        self.provider = OllamaProvider(model="qwen3:1.7b", transport=self.transport)
        self.provider.fallback_model = "qwen2.5:1.5b"
        self.provider.resource_budget = ResourceBudget.detect(
            requested="eco", total_bytes=4 * 1024**3,
            available_bytes=1578 * 1024**2, cores=2)
        self.request = ModelRequest(prompt="Qual sua função?")

    def test_missing_intermediate_selects_installed_small_model(self):
        with patch.object(ResourceBudget, "available_now_mib", return_value=1578):
            response = self.provider.generate(self.request)
        self.assertEqual(response.model, "qwen3:0.6b")
        self.assertEqual(self.transport.queries,
                         ["qwen3:1.7b", "qwen2.5:1.5b", "qwen3:0.6b"])
        self.assertEqual(len(self.transport.calls), 1)
        self.assertLessEqual(self.transport.calls[0]["options"]["num_thread"], 2)

    def test_no_admissible_model_does_not_infer(self):
        with patch.object(ResourceBudget, "available_now_mib", return_value=900):
            with self.assertRaises(ModelProviderResourceError):
                self.provider.generate(self.request)
        self.assertEqual(self.transport.calls, [])

    def test_primary_selected_when_memory_recovers(self):
        with patch.object(ResourceBudget, "available_now_mib", return_value=1578):
            self.provider.generate(self.request)
        with patch.object(ResourceBudget, "available_now_mib", return_value=2200):
            response = self.provider.generate(self.request)
        self.assertEqual(response.model, "qwen3:1.7b")

    def test_json_request_does_not_use_text_fallback(self):
        with patch.object(ResourceBudget, "available_now_mib", return_value=1578):
            with self.assertRaises(ModelProviderResourceError):
                self.provider.generate(ModelRequest(prompt="JSON", json_mode=True))
        self.assertEqual(self.transport.calls, [])

    def test_pinned_model_does_not_fallback(self):
        self.provider.fallback_model = None
        with patch.object(ResourceBudget, "available_now_mib", return_value=1578):
            with self.assertRaises(ModelProviderResourceError):
                self.provider.generate(self.request)
        self.assertEqual(self.transport.calls, [])
