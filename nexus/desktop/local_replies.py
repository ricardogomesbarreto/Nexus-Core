"""Small deterministic answers that do not require Ollama or computer tools.

Only strictly matched, read-only questions are answered locally. User command
requests still use the existing SecurityGate and planner.
"""

from datetime import datetime
import re
import unicodedata

from nexus.desktop.exact_answers import exact_answer
from nexus.agent.grounding import scheduling_request


def _normalize_question(message: str) -> str:
    normalized = unicodedata.normalize("NFKD", message).encode(
        "ascii", "ignore"
    ).decode("ascii").lower().strip()
    return re.sub(r"\s+", " ", normalized).rstrip(" ?!.")


def local_conversation_answer(message: str, *, now: datetime | None = None) -> str | None:
    if not isinstance(message, str):
        return None
    exact = exact_answer(message) or scheduling_request(message)
    if exact is not None:
        return exact
    # Match the original text before ASCII normalization can drop operators.
    calculation = re.fullmatch(
        r"(?:quanto (?:é|e|dá|da)|calcule)\s+(-?[0-9]{1,12})\s*"
        r"([+*×x-])\s*(-?[0-9]{1,12})[?!.]?", message.strip(), re.I,
    )
    if calculation:
        left, operator, right = calculation.groups()
        a, b = int(left), int(right)
        if operator == "+":
            return str(a + b)
        if operator == "-":
            return str(a - b)
        return str(a * b)
    question = _normalize_question(message)
    current = now if now is not None else datetime.now().astimezone()
    if question in {
        "que horas sao", "qual e a hora", "que horas sao agora",
        "me diga as horas", "qual horario agora", "qual e o horario agora",
    }:
        return f"Agora são {current:%H:%M}, no horário local deste computador."
    if question in {
        "que dia e hoje", "qual e a data de hoje", "qual a data de hoje",
        "qual e a data atual",
    }:
        return f"Hoje é {current:%d/%m/%Y}, conforme a data deste computador."
    if question in {
        "o que voce pode fazer", "o que voce consegue fazer",
        "quais sao suas capacidades", "como posso usar voce",
    }:
        return (
            "Posso conversar e responder perguntas com o Ollama local, quando o "
            "modelo estiver disponível. Posso ouvir com Vosk, falar com a voz "
            "selecionada e analisar uma imagem, tela ou câmera com autorização "
            "e um modelo visual instalado. Também posso consultar informações "
            "e arquivos permitidos e executar ações limitadas no X11, com as "
            "confirmações exigidas. A automação de aplicativos no Wayland, "
            "criar uma pasta por comando e abrir aplicativos como terminal e arquivos "
            "exigem confirmação individual. Posso abrir o navegador padrão "
            "quando você pedir. Abrir arquivos em aplicativos e "
            "automatizar programas no Wayland ainda não estão disponíveis."
        )
    return None
