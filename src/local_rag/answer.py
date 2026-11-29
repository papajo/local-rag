"""Cited, extractive answers with a relevance gate (the decline).

Design rules, all deliberate:
  - The answer is built ONLY from verbatim sentences in the retrieved
    chunks. No LLM generation in this demo, so nothing can be invented
    and faithfulness is verifiable by string match.
  - Every answer sentence carries a citation: source file + chunk index
    (+ section). A citation is only counted as correct if the cited
    chunk actually contains the sentence — checked in the eval harness.
  - If the best chunk is not relevant enough, the system declines with
    a fixed message. A decline is a correct outcome for an unanswerable
    question, and a failure if it fires on an answerable one.
"""

from __future__ import annotations

import re
import time
from dataclasses import dataclass, field

from local_rag.hybrid import TOKEN_RE, Chunk, HybridIndex, tokenize

# Relevance gate. The top chunk must pass all three:
#   - rerank score >= RELEVANCE_THRESHOLD
#   - query-term coverage >= MIN_COVERAGE (fraction of the question's
#     content words that appear in the chunk)
#   - at least MIN_SHARED_TERMS query terms shared with the chunk
# Why coverage: the rerank score of the top chunk is always >= 0.6 (its
# fused score is normalised to 1.0), so the rerank threshold alone can
# never decline anything. Coverage is the check that actually separates
# on-topic from off-topic top chunks. Tuned on the 10-question eval set —
# do not lower it to make a single question pass; re-run the full eval.
# Defaults live here; local_rag.config overrides them when present.
RELEVANCE_THRESHOLD = 0.35
MIN_COVERAGE = 0.5
MIN_SHARED_TERMS = 2
try:
    from local_rag.config import get_settings as _get_settings

    _settings = _get_settings()
    RELEVANCE_THRESHOLD = _settings.relevance_threshold
    MIN_COVERAGE = _settings.min_coverage
    MIN_SHARED_TERMS = _settings.min_shared_terms
except Exception:
    pass

DECLINE_TEXT = (
    "I can't answer that from the documents provided. "
    "They do not contain that information, so I won't guess. "
    "Please ask the firm directly, or rephrase the question using "
    "the documents' own wording."
)

SENTENCE_RE = re.compile(r"(?<=[.!?])\s+(?=[A-Z])")


def _sentences(text: str) -> list[str]:
    return [s.strip() for s in SENTENCE_RE.split(text.strip()) if s.strip()]


def _excerpt(text: str, max_chars: int = 900) -> str:
    """First ~900 chars of a chunk, cut at a word boundary.

    Excerpts are used instead of cherry-picked sentences: a numbered
    list ("1. marriage certificate. 2. financial affidavit…") survives
    intact, and the answer stays a verbatim passage, not a synthesis.
    900 matches the chunk size, so an excerpt is usually the whole
    chunk — the 500-char limit cut the flagship documents question
    off mid-list in the first eval run.
    """
    text = " ".join(text.split())
    if len(text) <= max_chars:
        return text
    cut = text[:max_chars].rsplit(" ", 1)[0]
    return cut + "…"


@dataclass
class Citation:
    source: str
    chunk_index: int
    section: str
    quote: str
    chunk_text: str = ""  # full text of the cited evidence (faithfulness check)
    # "chunk" (a passage) or "document" (the file's title line — used by
    # document listings, whose displayed title is not inside any chunk).
    level: str = "chunk"

    def label(self) -> str:
        if self.level == "document":
            return f"{self.source} (document title)"
        return f"{self.source} (chunk {self.chunk_index})"

    def to_dict(self) -> dict:
        """Structured form for JSON output and the review queue.

        A document-level citation (a listing's title) has no chunk: the
        title line is not inside any chunk, so chunk and section are None
        and the evidence is the H1 line itself (Qodo PR #3, finding 2).
        """
        if self.level == "document":
            return {"source": self.source, "level": "document", "chunk": None,
                    "section": None, "label": self.label(), "evidence": self.chunk_text}
        return {"source": self.source, "level": "chunk", "chunk": self.chunk_index,
                "section": self.section, "label": self.label()}


@dataclass
class Answer:
    question: str
    status: str  # "answered" or "declined"
    answer_text: str
    citations: list[Citation] = field(default_factory=list)
    top_score: float = 0.0
    retrieved: list[Chunk] = field(default_factory=list)
    latency_ms: float = 0.0
    # Which route produced this answer: "rag" (hybrid BM25 + TF-IDF, the
    # default and the fallback) or a deterministic tool from
    # local_rag.tools ("list_files", "phrase_lookup", "section_lookup").
    # Set by local_rag.agent.route_answer; plain answer() is always "rag".
    path: str = "rag"
    path_detail: str = ""


def _shared_terms(question: str, chunk: Chunk) -> int:
    return len(set(tokenize(question)) & set(tokenize(chunk.text)))


def answer(question: str, index: HybridIndex, top_k: int = 3) -> Answer:
    """Answer one question from the index, or decline."""
    started = time.monotonic()
    retrieved = index.search(question, top_k=top_k)
    latency_ms = (time.monotonic() - started) * 1000

    if not retrieved:
        return Answer(question, "declined", DECLINE_TEXT, [], 0.0, [], latency_ms)

    top = retrieved[0]
    shared = _shared_terms(question, top)
    if (top.rerank_score < RELEVANCE_THRESHOLD or top.coverage < MIN_COVERAGE
            or shared < MIN_SHARED_TERMS):
        return Answer(question, "declined", _decline_with_evidence(question, retrieved),
                      [], top.rerank_score, retrieved, latency_ms)

    # Extractive answer: verbatim excerpts from the top chunks, in
    # rerank order. The top chunk's excerpt first; a second chunk only
    # if the first is short. No sentence cherry-picking across chunks —
    # that pulled in off-topic sentences (e.g. a fee sentence for a
    # documents question) in the first eval run.
    picked: list[tuple[str, Chunk]] = []
    for chunk in retrieved:
        picked.append((_excerpt(chunk.text), chunk))
        if len(" ".join(p[0] for p in picked)) >= 500:
            break
    picked = picked[:2]

    # Refusal check: if the question asks for a *value* (a fee, a
    # deadline, a date) and a passage that would be cited says the
    # documents do not contain that value, decline instead of quoting
    # general text as if it were the answer. Example: a specific-case
    # deadline question retrieves the policy sentence "It does not state
    # the deadline for any specific client's case" — quoting that as an
    # answer would mislead; declining with it as evidence is correct. A
    # question that asks *what* is refused ("What cases does the firm
    # not take on?") is not value-seeking, so it is answered, not
    # declined. Every chunk that will be cited is checked (Qodo PR #2,
    # finding 9 — checking only the first let a refusal sentence in the
    # second cited chunk be quoted inside an "answered" result); chunks
    # that are retrieved but never cited are ignored, so an unrelated
    # lower-ranked chunk still cannot block a good answer.
    if missing_value_kind(question, [chunk for _, chunk in picked]):
        # Plain decline, no "what the documents do say" quote: the
        # closest passage is exactly the unrelated one we refuse to show.
        return Answer(question, "declined", DECLINE_TEXT, [], top.rerank_score,
                      retrieved, latency_ms)

    refusal = _refusal_sentence(question, [chunk for _, chunk in picked])
    if refusal is not None:
        return Answer(question, "declined",
                      DECLINE_TEXT + f" What the documents do say: \"{refusal}\"",
                      [], top.rerank_score, retrieved, latency_ms)

    citations = [
        Citation(chunk.source, chunk.chunk_index, chunk.section, excerpt, chunk.text)
        for excerpt, chunk in picked
    ]
    answer_text = " ".join(
        f"{excerpt} [{citation.label()}]"
        for (excerpt, _), citation in zip(picked, citations)
    )
    return Answer(question, "answered", answer_text, citations,
                  top.rerank_score, retrieved, latency_ms)


# Missing-value check (BACKLOG P2, known failure K2). A question that
# asks for a money value names its KIND: a salary, a fee, a budget. If no
# passage that would be quoted names that kind of value at all (no word
# from its group below), the documents cannot hold the answer, however
# many other words match. "What is the executive director's salary?"
# shares "executive director" with the AI-tools section; quoting it read
# like an answer. Groups hold plain synonyms, so "How much does document
# review cost?" still finds "Document review, hourly: $200 per hour" via
# "hourly". Deliberately small and money-only: dates and durations are
# handled by the refusal check below.
VALUE_KINDS: tuple[frozenset[str], ...] = (
    frozenset({"salary", "salaries", "pay", "paid", "wage", "wages",
               "compensation", "earn", "earns", "income", "hourly", "rate", "rates"}),
    frozenset({"fee", "fees", "cost", "costs", "price", "prices", "charge",
               "charges", "rate", "rates", "hourly", "billed", "$"}),
    frozenset({"budget", "budgets", "revenue", "funding", "spending"}),
)


def missing_value_kind(question: str, chunks: list[Chunk]) -> bool:
    """True when the question asks for a kind of money value that none of
    the chunks to be quoted names. Chunks with a "$" figure count as naming
    a fee/price; a salary still needs a pay word."""
    asked = set(TOKEN_RE.findall(question.lower()))
    text = " ".join(c.text for c in chunks).lower()
    words = set(TOKEN_RE.findall(text)) | ({"$"} if "$" in text else set())
    for kind in VALUE_KINDS:
        hits = asked & kind
        if hits and not (words & kind):
            return True
    return False


VALUE_TERMS = {"fee", "cost", "price", "deadline", "date", "when",
               "amount", "much", "specific", "long"}
REFUSAL_PHRASES = ("does not", "do not", "will not", "never")


def _refusal_sentence(question: str, retrieved: list[Chunk]) -> str | None:
    """A refusal sentence that denies the value the question asks for.

    Returns the sentence, or None. Only fires for value-seeking
    questions, so "what do you not take on?" still gets answered.
    """
    hit = _refusal_hit(question, retrieved)
    return hit[0] if hit else None


def _refusal_hit(question: str, retrieved: list[Chunk]) -> tuple[str, Chunk] | None:
    """(refusal sentence, the chunk it came from), or None.

    The chunk is returned with the sentence so a decline cites the chunk
    the sentence was really found in — re-finding it by text failed when
    the sentence had repeated spaces, and the first chunk was cited
    instead (Qodo PR #3, finding 1). Whitespace inside a sentence is
    collapsed, as in excerpts, so "does  not" still reads as a refusal.
    """
    query_terms = set(tokenize(question))
    # Raw tokens for the value check: "when" is a retrieval stopword, so
    # tokenize() strips it and "When is ..." questions were never seen
    # as value questions.
    raw_terms = set(TOKEN_RE.findall(question.lower()))
    if not (raw_terms & VALUE_TERMS):
        return None
    for chunk in retrieved:
        for raw in _sentences(chunk.text):
            sentence = " ".join(raw.split())
            lowered = sentence.lower()
            if not any(p in lowered for p in REFUSAL_PHRASES):
                continue
            if len(query_terms & set(tokenize(sentence))) >= MIN_SHARED_TERMS:
                return sentence, chunk
    return None


def _decline_with_evidence(question: str, retrieved: list[Chunk]) -> str:
    """Decline, plus the closest thing the documents do say, if any.

    When the top chunk shares at least two query terms, quote its most
    relevant sentence as evidence — e.g. for a specific-case deadline
    question, the policy sentence that says the policy does not state
    a specific client's deadline. The status stays "declined": the
    evidence explains the decline, it does not turn it into an answer.
    """
    query_terms = set(tokenize(question))
    for chunk in retrieved:
        if _shared_terms(question, chunk) < MIN_SHARED_TERMS:
            continue
        best: tuple[int, str] | None = None
        for sentence in _sentences(chunk.text):
            overlap = len(query_terms & set(tokenize(sentence)))
            if best is None or overlap > best[0]:
                best = (overlap, sentence)
        if best and best[0] >= MIN_SHARED_TERMS:
            return (DECLINE_TEXT + f" What the documents do say: "
                    f"\"{best[1]}\" [{chunk.citation()}]")
    return DECLINE_TEXT
