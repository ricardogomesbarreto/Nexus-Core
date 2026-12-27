"""Read-only PT-BR operations with an explicit and unambiguous input."""
import re
import unicodedata

_QUOTED = re.compile(r'"([^"“”]*)"|“([^"“”]*)”')
_COUNT = re.compile(
    r'(?:quantas palavras (?:ha|tem|existem)(?: (?:na frase|no texto|em))?'
    r'|conte as palavras(?: (?:da frase|do texto|em))?'
    r'|quantos (?:itens|termos) separados por espacos (?:ha|existem)(?: na frase)?)'
    r'\s*:?\s*<texto>[?!.]?', re.I)
_COMPARE = re.compile(
    r"(?P<a>[^\W\d_]{1,40}) (?P<verb>leu|fez|tem|comprou|ganhou|vendeu|marcou|escreveu|correu) "
    r"(?P<x>[0-9]{1,12}) (?P<unit>[^\W\d_]{1,32})(?:, | e )"
    r"(?P<b>[^\W\d_]{1,40}) (?P=verb) (?P<y>[0-9]{1,12})(?: (?P=unit))?\. "
    r"quem (?P=verb) (?P<direction>mais|menos)(?: e por quant[oa]s?)?\?", re.I)


def exact_answer(message: str) -> str | None:
    text = unicodedata.normalize('NFC', message.strip())
    if len(text) > 4000:
        return None
    if text.count('"') + text.count('“') + text.count('”') == 2:
        quote = _QUOTED.search(text)
        if quote:
            outside = text[:quote.start()] + '<texto>' + text[quote.end():]
            outside = ''.join(c for c in unicodedata.normalize('NFD', outside.casefold())
                              if not unicodedata.combining(c))
            outside = ' '.join(outside.split())
            # In a passage followed by a question, only count the unique quote.
            question = re.split(r"[.!] ", outside)[-1]
            refers_to_quote = re.fullmatch(
                r'quant(?:as palavras|os (?:itens|termos) separados por espacos) '
                r'(?:ha|existem)(?: (?:na frase|no texto|no trecho))? entre aspas[?]', question
            )
            if _COUNT.fullmatch(outside) or refers_to_quote:
                return str(len(quote.group(0)[1:-1].split()))
        return None
    match = _COMPARE.fullmatch(' '.join(text.split()))
    if not match or match['a'].casefold() == match['b'].casefold():
        return None
    x, y = int(match['x']), int(match['y'])
    if x == y:
        return f"Empate entre {match['a']} e {match['b']}. A diferença é zero."
    winner = match['a'] if (x > y) == (match['direction'].lower() == 'mais') else match['b']
    return f"{winner}. A diferença é de {abs(x-y)}."
