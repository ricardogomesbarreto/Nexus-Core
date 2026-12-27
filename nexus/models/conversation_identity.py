"""Identidade local e referências explícitas da conversa."""
import re
import unicodedata

AUTHOR = "Professor Ricardo Barreto"
INTRO = f"Sou o NEXUS CORE, assistente de inteligência artificial local para Linux desenvolvido pelo {AUTHOR}."
GUIDE = f"Você é o NEXUS CORE, desenvolvido pelo {AUTHOR}. Só mencione recursos e memórias disponíveis."


def normalized(question):
    folded = unicodedata.normalize("NFD", question.casefold())
    plain = "".join(c for c in folded if not unicodedata.combining(c))
    return " ".join(plain.split()).strip(" ?!.,").removeprefix("por favor, ")


def identity_answer(question):
    q = normalized(question)
    if re.fullmatch(r"(?:quem|(?:qual|que) empresa) (?:(?:te|lhe) (?:criou|desenvolveu|programou)|(?:criou|desenvolveu|programou) (?:voce|(?:o )?nexus core))", q) or re.fullmatch(
            r"(?:quem|qual) (?:e )?(?:(?:o )?seu (?:criador|desenvolvedor|autor)|o (?:autor|criador|desenvolvedor) do nexus core)", q):
        return f"O {AUTHOR} desenvolveu o NEXUS CORE."
    if q in {"quem e voce", "quem voce e", "qual seu nome", "qual e o seu nome", "o que e o nexus core"}:
        return INTRO
    if re.fullmatch(r"qual (?:e )?(?:a )?sua (?:funcao|finalidade)|o que voce (?:faz|pode fazer)", q):
        return INTRO + " Posso responder perguntas, analisar imagens e documentos e interagir por voz, conforme os recursos disponíveis."
    return None


def previous_summary(question):
    return bool(re.fullmatch(
        r"(?:(?:voce )?(?:pode|poderia) )?(?:resuma|resumir|sintetize|sintetizar|faca um resumo d[ae]) "
        r"(?:a )?(?:sua )?(?:resposta anterior|ultima resposta)(?: em (?:uma|1) frase)?",
        normalized(question)))
