"""Display normalization only: preserve the SIVA source and all stop IDs."""
import re
import unicodedata

ACRONYMS = {"ARA", "BBVA", "CC", "CDV", "EDS", "EPS", "ICA", "IE", "IPUC", "PIR",
            "SENA", "SIVA", "UNAD", "UPC", "I", "II", "III", "IV", "V", "R"}
LOWER = {"a", "al", "de", "del", "el", "la", "las", "los", "y", "en", "con"}


def normalize_name(value):
    name = " ".join(unicodedata.normalize("NFC", value).split())
    # Canonicalize abbreviations without changing the source identifier or name.
    name = re.sub(r"\bI\.?\s*E\.?(?=\s|$)", "I.E.", name, flags=re.I)
    words = name.split()
    if not name or not name.isupper():
        return name
    result = []
    for i, word in enumerate(words):
        if word.upper() in ACRONYMS or word in {"I.E.", "U.", "AV.", "URB.", "ETP."}:
            result.append({"AV.":"Av.","URB.":"Urb.","ETP.":"Etp."}.get(word,word))
        elif re.fullmatch(r"\d+[A-Z0-9]*", word):
            result.append(word)
        elif i and word.lower() in LOWER:
            result.append(word.lower())
        else:
            result.append(word.title())
    return " ".join(result)
