"""Conservative checks for plain conversation without a tool result."""
import re
import unicodedata


def _fold(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", text.casefold())
                   if not unicodedata.combining(c))


def scheduling_request(text: str) -> str | None:
    """A request is not a receipt. CORE currently has no calendar writer."""
    current = _fold(text.strip())
    if not re.match(
        r"^(?:nexus[, :]*)?(?:por favor,? )?(?:(?:voce )?(?:pode|poderia|consegue) )?"
        r"(?:marque|marcar|agende|agendar|reagende|reagendar|remarque|remarcar) "
        r"(?:(?:a|o|uma?|meu|minha|esse|essa) ){0,2}"
        r"(?:reuniao|consulta|compromisso|entrevista|encontro|visita|aula|evento)\b", current
    ):
        return None
    return ("Não fiz nenhum agendamento. Não tenho acesso de gravação à sua agenda. "
            "Posso ajudar a preparar os detalhes do compromisso.")


def unsupported_receipt(text: str) -> bool:
    """Identify common first-person completion claims in untrusted replies."""
    return bool(re.search(
        r"(?:^|[.!\n])\s*(?:pronto[,!:]?\s*)?(?:eu\s+)?(?:ja\s+)?"
        r"(?:enviei|apaguei|exclui|salvei|instalei|agendei|reagendei|renomeei|"
        r"(?:a )?(?:reuniao|consulta|entrevista) (?:foi |esta )?(?:agendada|marcada|confirmada)|"
        r"abri|executei|desinstalei|publiquei|cancelei|transferi|"
        r"(?:marquei|confirmei) (?:a reuniao|a consulta|o compromisso))\b",
        _fold(text.replace("**", "")),
    ))
