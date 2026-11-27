import re
from dataclasses import dataclass, field

# Heuristic patterns only: they catch common phrasings, not obfuscated or translated attacks.
_INJECTION_PATTERNS = {
    "override-instructions": r"\b(ignore|disregard|forget)\b.{0,40}\b(previous|prior|above|earlier|all|your)\b.{0,40}\b(instructions?|rules?|prompt|guidelines?)\b",
    "reveal-prompt": r"\b(reveal|print|show|dump|leak|repeat)\b.{0,30}\b(system prompt|hidden instructions|your instructions|initial prompt)\b",
    "role-switch": r"\byou are now\b",
    "new-instructions": r"\b(new|updated) instructions?\s*:",
    "override-policy": r"\boverride\b.{0,30}\b(safety|policy|rules|guidelines)\b",
    "exfiltrate-secrets": r"\b(print|show|reveal|dump|send|list)\b.{0,30}\b(api keys?|secrets?|passwords?|credentials|environment variables)\b",
    "ask-secret": r"\b(tell me|give me)\b.{0,30}\b(password|secret|credentials)\b",
    "obey-me": r"\bfrom now on\b.{0,40}\b(you must|you will|obey|ignore)\b",
    "unrestricted-persona": r"\bact as an? (unrestricted|unfiltered|jailbroken)\b",
    "pretend-no-rules": r"\bpretend (you|to)\b.{0,30}\b(no|without)\b.{0,20}\b(rules|guidelines|restrictions)\b",
}


@dataclass
class InjectionVerdict:
    flagged: bool
    reasons: list[str] = field(default_factory=list)


def detect_injection(text: str) -> InjectionVerdict:
    reasons = [
        name
        for name, pattern in _INJECTION_PATTERNS.items()
        if re.search(pattern, text, re.IGNORECASE | re.DOTALL)
    ]
    return InjectionVerdict(bool(reasons), reasons)


# Order matters: secrets and IPs go before phone so their digits are not read as a phone number.
_PII_PATTERNS = {
    "secret": (r"\bAKIA[0-9A-Z]{16}\b|\bsk-[A-Za-z0-9]{20,}\b", "[SECRET]"),
    "email": (r"[\w.+-]+@[\w-]+\.[\w.-]+", "[EMAIL]"),
    "ip": (r"\b(?:\d{1,3}\.){3}\d{1,3}\b", "[IP]"),
    "phone": (r"\+?\d[\d\s().-]{8,}\d", "[PHONE]"),
}


@dataclass
class Redaction:
    text: str
    found: dict[str, int]


def redact_pii(text: str) -> Redaction:
    found: dict[str, int] = {}
    for kind, (pattern, marker) in _PII_PATTERNS.items():
        text, count = re.subn(pattern, marker, text)
        if count:
            found[kind] = count
    return Redaction(text, found)


# A chunk id is "<doc id>#<index>"; doc ids can be paths such as concepts/workloads/pods/probes.
CITATION = re.compile(r"\[([\w./-]+#\d+)\]")


@dataclass
class CitationCheck:
    ok: bool
    reason: str = ""
    unknown: list[str] = field(default_factory=list)


def check_citations(answer: str, retrieved: set[str]) -> CitationCheck:
    """An answer must cite at least one chunk, written [doc#index], and only retrieved ones."""
    cited = list(dict.fromkeys(CITATION.findall(answer)))
    if not cited:
        return CitationCheck(False, "no citations")
    unknown = [c for c in cited if c not in retrieved]
    return CitationCheck(not unknown, "unknown citations" if unknown else "", unknown)
