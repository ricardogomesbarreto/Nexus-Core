"""Limited reference checks for synthetic, public technical questions.

The rules detect known critical errors, not universal factual correctness.
They are test-only and are never used to generate application answers.
"""
import re
import unicodedata


def normalized(answer):
    text = unicodedata.normalize("NFKD", answer.casefold()).encode("ascii", "ignore").decode()
    # Formatting is not a conceptual error.
    return re.sub(r"[*_`]", "", text)


def check_definition(answer):
    text = normalized(answer)
    assert re.search(r"\bissues?\b", text) and re.search(r"\btags?\b", text), answer
    assert not re.search(r"https?://|your-repo-name|\baue\b", text), answer
    # Check concepts in their own clauses, not anywhere in the reply.
    issue = re.split(r"\btags?\b", text, maxsplit=1)[0]
    tag = re.split(r"\btags?\b", text, maxsplit=1)[1]
    assert re.search(r"problema|tarefa|erro|melhoria|solicita|bug", issue), answer
    assert not re.search(r"\b(?:e|como|representa)\s+(?:uma?\s+)?(?:etiqueta|rotulo|label)\b", issue), answer
    assert re.search(r"\bcommits?\b", tag), answer
    assert re.search(r"marc|referenc|identif|apont|nome|versao|versoes", tag), answer
    assert not re.search(r"(?:adicion|atribu|apont|marc|associ)[^.?!]{0,90}\b(?:issues?|pull requests?)\b", tag), answer
    # The observed RC48 error describes a tag as attached to a file/directory.
    assert not re.search(r"(?:adicion|atribu|apont|marc|associ)[^.?!]{0,75}\b(?:arquivo|diretorio)s?\b", tag), answer


def check_dns(answer):
    text = normalized(answer)
    assert re.search(r"\bdns\b", text), answer
    assert re.search(r"dominio", text) and re.search(r"\bip\b", text), answer
    assert re.search(r"traduz|resolv|conver|associa|mape|transform|encontr|relacion", text), answer
    assert not re.search(r"\bissues?\b|\btags?\b|your-repo-name|https?://", text), answer
    assert not re.search(r"(?:nomea|nomes? (?:de|para)|sistema de nomes)[^.?!]{0,45}\barquivos?\b", text), answer


def check_dns_negative(answer):
    text = normalized(answer)
    assert re.search(r"\bnao\b", text), answer
    assert re.search(r"nao[^.?!]{0,65}(?:armazena|guarda|hospeda|contem|serve|mantem)", text), answer
    check_dns(answer)
