import os

from nexus.models.ollama_provider import OllamaProvider
from nexus.models.ollama_transport import OllamaTransport
from nexus.models.router import ModelRouter

# Text-only alternative, smaller than the multimodal checkpoint.
# RC47 quality and memory acceptance are required before promotion.
LIGHT_TEXT_MODEL = "llama3.2:1b-instruct-q4_K_M"


def build_model_router(
    settings,
    *,
    transport_factory=OllamaTransport,
    provider_factory=OllamaProvider,
) -> ModelRouter:
    """
    Compõe a Model Layer provider-agnostic do Nexus Core.

    A construção é puramente estrutural: nenhum acesso ao
    backend ou inferência ocorre nesta etapa.
    """

    transport = transport_factory(
        base_url=settings.local_model_base_url,
    )

    provider = provider_factory(
        model=settings.local_model_name,
        transport=transport,
        timeout=settings.local_model_timeout,
    )
    if type(provider) is OllamaProvider:
        # Keep custom/legacy provider factory signatures fully compatible.
        # The budget is a pure, local hardware query with no inference.
        from nexus.models.resource_budget import ResourceBudget
        provider.resource_budget = ResourceBudget.detect()
        # Automatic selection is enabled only for the default model. An
        # explicit model remains pinned unless the user opts in.
        choice = os.environ.get("NEXUS_TEXT_MODEL_FALLBACK", "auto")
        if (settings.local_model_name == "qwen3:1.7b"
                and (choice == "1" or (choice == "auto" and
                     "NEXUS_LOCAL_MODEL_NAME" not in os.environ))):
            provider.fallback_model = LIGHT_TEXT_MODEL

    return ModelRouter(
        providers=[provider],
        default_provider_id="ollama",
    )
