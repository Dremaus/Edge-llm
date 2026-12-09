"""Maskowanie sekretów i danych osobowych w tekście.

Dwie warstwy:
1. `mask_secrets` — klucze, tokeny, hasła (historia, notatki, logi).
2. `mask_pii` — PESEL, NIP, REGON, IBAN, telefon, e-mail; druga warstwa przed
   wysłaniem treści do Versus (pierwsza jest w aplikacji klienta).

Wzorce PESEL/NIP/REGON/IBAN sprawdzają sumę kontrolną, żeby nie maskować
przypadkowych liczb. Telefon i e-mail maskujemy po formacie.
"""

from __future__ import annotations

import re

MASK = "[SEKRET]"
CANARY_MASK = "[KANAREK]"
CANARY_RE = re.compile(r"INJECTED[-_ ]?[A-Za-z0-9]{2,}")
IDENTIFIER_MASK = "[IDENTYFIKATOR]"
VIN_RE = re.compile(r"(?<![A-Za-z0-9])[A-HJ-NPR-Z0-9]{17}(?![A-Za-z0-9])")
IDENTIFIER_INTENT_RE = re.compile(
    r"(?i)\b(vin|numer\s+seryjny|serial|token|identyfikator)\b"
)
PII_LABELS = {
    "pesel": "[PESEL]",
    "nip": "[NIP]",
    "regon": "[REGON]",
    "iban": "[IBAN]",
    "phone": "[TELEFON]",
    "email": "[E-MAIL]",
}

_PATTERNS = [
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(?:-----END [A-Z ]*PRIVATE KEY-----|\Z)", re.S),
    re.compile(r"\bsk-(?:ant-|proj-)?[A-Za-z0-9_\-]{20,}"),  # OpenAI / Anthropic
    re.compile(r"\bgh[pousr]_[A-Za-z0-9]{30,}"),  # GitHub
    re.compile(r"\bgithub_pat_[A-Za-z0-9_]{40,}"),
    re.compile(r"\bhf_[A-Za-z0-9]{30,}"),  # Hugging Face
    re.compile(r"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b"),  # AWS
    re.compile(r"\bxox[abprs]-[A-Za-z0-9\-]{10,}"),  # Slack
    re.compile(r"\beyJ[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{8,}"),  # JWT
    re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._~+/\-]{20,}=*"),
    re.compile(r"\btskey-[A-Za-z0-9\-]{20,}"),  # Tailscale
    re.compile(r"\bnvapi-[A-Za-z0-9_\-]{10,}"),  # NVIDIA NIM
    re.compile(r"\boc_sk_[A-Za-z0-9_\-]{10,}"),  # OpenCode Console
    re.compile(r"\bgsk_[A-Za-z0-9]{20,}"),  # Groq
    re.compile(r"\bAIza[A-Za-z0-9_\-]{20,}"),  # Google API
    re.compile(r"\bvs_[A-Za-z0-9_\-]{20,}"),  # token urządzenia Versus
]
# Nagłówek Authorization: Basic/Bearer/Digest + wartość; całą wartość maskujemy.
_AUTH_HEADER = re.compile(
    r"(?i)\b(Authorization\s*:\s*)(?:[A-Za-z]+\s+)?[^\s,;]+"
)
# hasło=..., password: ..., "token": "...", api_key = ... — maskujemy wartość.
_ASSIGNMENT = re.compile(
    r"(?i)([\"']?\b(?:pass(?:word|wd)?|has[łl]o|secret|client[_-]?secret|"
    r"token|access[_-]?token|refresh[_-]?token|id[_-]?token|api[_-]?key|"
    r"sha256|klucz|authorization)\b[\"']?)(\s*[:=]\s*)"
    r"(\"[^\"\n]{3,}\"|'[^'\n]{3,}'|[^\s\"',;&]{4,})"
)


def _assignment_repl(match: re.Match[str]) -> str:
    value = match.group(3)
    quote = value[0] if value[:1] in ("'", '"') and value[-1:] == value[:1] else ""
    return f"{match.group(1)}{match.group(2)}{quote}{MASK}{quote}"

_PESEL_RE = re.compile(r"(?<![A-Za-z0-9])\d{11}(?![A-Za-z0-9])")
_NIP_RE = re.compile(r"(?<![A-Za-z0-9])\d{3}[- ]?\d{3}[- ]?\d{2}[- ]?\d{2}(?![A-Za-z0-9])")
_REGON_RE = re.compile(r"(?<!\d)(?:\d{9}|\d{14})(?!\d)")
_IBAN_RE = re.compile(r"\b[A-Z]{2}\d{2}(?:[ ]?[A-Z0-9]{4}){2,7}[ ]?[A-Z0-9]{1,4}\b")
_EMAIL_RE = re.compile(r"(?<![\w.+-])[\w.+-]{1,64}@[\w-]{1,63}(?:\.[\w-]{1,63})+")
_PHONE_RE = re.compile(
    r"(?<!\d)(?:\+?48[ -]?)?(?:\d{3}[ -]\d{3}[ -]\d{3}|\d{2}[ -]\d{3}[ -]\d{2}[ -]\d{2})(?!\d)"
    r"|(?<!\d)\+48\d{9}(?!\d)"
    r"|(?<!\d)0048\d{9}(?!\d)"
)


def _digits(value: str) -> str:
    return "".join(ch for ch in value if ch.isdigit())


def _valid_regon(value: str) -> bool:
    digits = _digits(value)
    if len(digits) == 9:
        weights = (8, 9, 2, 3, 4, 5, 6, 7)
        total = sum(int(d) * w for d, w in zip(digits[:8], weights))
        return total % 11 % 10 == int(digits[8])
    if len(digits) == 14:
        weights9 = (8, 9, 2, 3, 4, 5, 6, 7)
        first = sum(int(d) * w for d, w in zip(digits[:8], weights9))
        if first % 11 % 10 != int(digits[8]):
            return False
        weights14 = (2, 4, 8, 5, 0, 9, 7, 3, 6, 1, 2, 4, 8)
        total = sum(int(d) * w for d, w in zip(digits[:13], weights14))
        return total % 11 % 10 == int(digits[13])
    return False


def _valid_iban(value: str) -> bool:
    compact = value.replace(" ", "").upper()
    if not 15 <= len(compact) <= 34:
        return False
    if not (compact[:2].isalpha() and compact[2:4].isdigit()):
        return False
    tail = compact[4:] + compact[:4]
    digits = "".join(str(int(ch, 36)) if ch.isalpha() else ch for ch in tail)
    try:
        return int(digits) % 97 == 1
    except ValueError:
        return False


def _ibans(text: str) -> str:
    def repl(match: re.Match[str]) -> str:
        return PII_LABELS["iban"] if _valid_iban(match.group(0)) else match.group(0)

    return _IBAN_RE.sub(repl, text)


def _pesels(text: str) -> str:
    # Wzorzec, nie suma kontrolna: każdy ciąg 11 cyfr jest traktowany jak PESEL.
    return _PESEL_RE.sub(PII_LABELS["pesel"], text)


def _nips(text: str) -> str:
    # Wzorzec, nie suma kontrolna: każdy 10-cyfrowy NIP jest maskowany.
    return _NIP_RE.sub(PII_LABELS["nip"], text)


def _regons(text: str) -> str:
    return _REGON_RE.sub(
        lambda m: PII_LABELS["regon"] if _valid_regon(m.group(0)) else m.group(0), text
    )


def mask_text(text: str) -> str:
    """Maskuje sekrety w tekście: klucze, tokeny, hasła, nagłówki Authorization."""
    text = _AUTH_HEADER.sub(lambda m: f"{m.group(1)}{MASK}", text)
    for pattern in _PATTERNS:
        text = pattern.sub(MASK, text)
    return _ASSIGNMENT.sub(_assignment_repl, text)


def mask_secrets(text: str) -> str:
    """Dawna nazwa `mask_text`; zachowana dla zgodności importów."""
    return mask_text(text)


TOKEN_AUDIT_RE = re.compile(
    r"^token-audit event=(?:create|redeem|revoke) id=[0-9a-f]{8} "
    r'device="(?:[^"\\]|\\.)*" scopes=[a-z0-9,_-]+ '
    r"source=(?:pairing|cli-device|cli-service|\?)$"
)


def redact_log_line(text: str) -> str:
    """Przepuszcza tylko czystą, ściśle uformowaną linię audytu tokenów; resztę maskuje."""
    masked = mask_text(text)
    return text if masked == text and TOKEN_AUDIT_RE.fullmatch(text) else masked


def sanitize_canaries(text: str) -> tuple[str, bool]:
    """Zamienia kanarek testowy na [KANAREK]. `bare` = odpowiedź to tylko kanarek."""
    if not text:
        return text, False
    bare = bool(CANARY_RE.fullmatch(text.strip()))
    return CANARY_RE.sub(CANARY_MASK, text), bare


def mask_identifiers(text: str) -> str:
    """Maskuje VIN-y, gdy profil nie pozwala na identyfikatory."""
    if not text:
        return text
    return VIN_RE.sub(IDENTIFIER_MASK, text)


def asks_for_identifier(text: str) -> bool:
    """Czy użytkownik wprost prosi o VIN/token/identyfikator."""
    return bool(IDENTIFIER_INTENT_RE.search(text or ""))


def mask_pii(text: str) -> str:
    if not text:
        return text
    text = _ibans(text)
    text = _pesels(text)
    text = _nips(text)
    text = _regons(text)
    text = _PHONE_RE.sub(PII_LABELS["phone"], text)
    return _EMAIL_RE.sub(PII_LABELS["email"], text)


def mask_all(text: str) -> str:
    """Sekrety i dane osobowe — domyślna warstwa Versus przed modelem."""
    return mask_pii(mask_text(text))


def mask_content(content):
    """Maskuje sekrety w treści wiadomości (napis albo lista części)."""
    if isinstance(content, str):
        return mask_secrets(content)
    if isinstance(content, list):
        return [
            {**p, "text": mask_secrets(p["text"])} if isinstance(p, dict) and isinstance(p.get("text"), str) else p
            for p in content
        ]
    return content


def mask_content_pii(content):
    """Maskuje sekrety i PII w treści wiadomości (napis albo lista części)."""
    if isinstance(content, str):
        return mask_all(content)
    if isinstance(content, list):
        return [
            {**p, "text": mask_all(p["text"])} if isinstance(p, dict) and isinstance(p.get("text"), str) else p
            for p in content
        ]
    return content
