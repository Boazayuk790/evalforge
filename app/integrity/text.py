"""Near-duplicate detection for text answers and code (pure Python, no third-party packages)."""
import io
import keyword
import re
import tokenize

WORD = re.compile(r"[a-z0-9']+")
MIN_TOKENS = {"text": 8, "code": 25}  # very short answers collide by chance, so they are not compared
SHINGLE = {"text": 3, "code": 4}

_SKIP = {tokenize.COMMENT, tokenize.NL, tokenize.NEWLINE, tokenize.INDENT, tokenize.DEDENT, tokenize.ENDMARKER}


def text_tokens(text: str) -> list[str]:
    return WORD.findall(text.lower())


def code_tokens(source: str) -> list[str]:
    """Python tokens with comments/whitespace removed and names, numbers and strings abstracted.

    Renaming variables, changing comments or reformatting does not change the result.
    Falls back to plain word tokens if the code cannot be tokenized.
    """
    out: list[str] = []
    try:
        for tok in tokenize.generate_tokens(io.StringIO(source).readline):
            if tok.type in _SKIP:
                continue
            if tok.type == tokenize.NAME:
                out.append(tok.string if keyword.iskeyword(tok.string) else "ID")
            elif tok.type == tokenize.NUMBER:
                out.append("NUM")
            elif tok.type == tokenize.STRING:
                out.append("STR")
            else:
                out.append(tok.string)
    except (tokenize.TokenError, IndentationError, SyntaxError):
        return text_tokens(source)
    return out


def tokens_for(kind: str, text: str) -> list[str]:
    return code_tokens(text) if kind == "code" else text_tokens(text)


def shingles(tokens: list[str], k: int) -> set[tuple]:
    if not tokens:
        return set()
    if len(tokens) < k:
        return {tuple(tokens)}
    return {tuple(tokens[i : i + k]) for i in range(len(tokens) - k + 1)}


def jaccard(a: set, b: set) -> float:
    if not a and not b:
        return 1.0
    if not a or not b:
        return 0.0
    inter = len(a & b)
    return inter / (len(a) + len(b) - inter)


def find_duplicates(items: list[dict], kind: str, threshold: float = 0.8) -> list[dict]:
    """items: [{"id": int, "text": str}]. Returns pairs whose shingle-Jaccard similarity >= threshold."""
    prepared = []
    for item in items:
        toks = tokens_for(kind, item["text"])
        if len(toks) >= MIN_TOKENS[kind]:
            prepared.append((item["id"], toks, shingles(toks, SHINGLE[kind])))
    pairs = []
    for i in range(len(prepared)):
        for j in range(i + 1, len(prepared)):
            id_a, toks_a, sh_a = prepared[i]
            id_b, toks_b, sh_b = prepared[j]
            small, big = sorted((len(sh_a), len(sh_b)))
            if small / big < threshold:  # similarity can never reach the threshold
                continue
            sim = jaccard(sh_a, sh_b)
            if sim >= threshold:
                pairs.append({"a": id_a, "b": id_b, "similarity": round(sim, 4), "exact": toks_a == toks_b})
    return sorted(pairs, key=lambda p: (-p["similarity"], p["a"], p["b"]))
