"""Resolve short dependent searches from cited user questions, never generated text."""
import re

from app.rag.support import presence_topic


def is_transformation(message: str) -> bool:
    text = " ".join(message.casefold().split()).strip(" .?!")
    text = re.sub(r"^(?:please |can you |could you )+", "", text)
    return bool(re.fullmatch(
        r"(?:make (?:it|that|this|the answer) (?:shorter|simpler|more concise)"
        r"|(?:rewrite|rephrase) (?:it|that|this)(?: professionally| more simply)?"
        r"|(?:explain|say) (?:it|that|this) (?:more simply|in simple (?:words|language))"
        r"|put (?:it|that|this) in bullet points)", text))


def followup_detail(message: str) -> str | None:
    """None means standalone; an empty detail asks to repeat or expand the subject."""
    text = " ".join(message.split()).strip(" .?!")
    operation = re.fullmatch(
        r"(?:what about|how about|and|explain|what is|what are) (?:its |their )?"
        r"((?:time |space )?complexity|insertion|deletion|search|updates?|rotations?|"
        r"examples?|advantages?|disadvantages?|limitations?|applications?|cost|risks?|benefits?)",
        text, re.I)
    if operation:
        return operation[1].casefold()
    if re.fullmatch(r"(?:explain|expand on|elaborate on|summari[sz]e) (?:it|that|this|them)(?: again| further)?"
                    r"|tell me more(?: about (?:it|that|them))?|how does (?:it|that) work"
                    r"|what about (?:it|that|them)|go on|continue", text, re.I):
        return ""
    return None


def resolve_search(detail: str, history: list[str]) -> str | None:
    """Newest first. Never jump past an unsupported turn or guess between listed subjects."""
    for question in history:
        prior = followup_detail(question)
        if prior is not None:
            detail = detail or prior
            continue
        # A cited topic-presence question resolves to its topic so the follow-up detail still searches it.
        subject = presence_topic(question) or " ".join(question.split()).strip(" .?!")
        subject = re.sub(r"^(?:(?:hi|hey|hello),? )?(?:please )?(?:explain|describe|define|"
                         r"what is|what are|tell me about|what about|how about) ", "", subject, flags=re.I)
        subject = re.sub(r" (?:from|in) (?:my|the|this) (?:pdf|notes|document|file)$", "", subject, flags=re.I)
        if (not subject or len(subject) > 160 or re.search(
                r"[,;/?]|\b(?:compare|versus|vs|and|or|between|these|them|both|those|they)\b", subject, re.I)):
            return None
        return f"{subject} {detail}".strip()
    return None
