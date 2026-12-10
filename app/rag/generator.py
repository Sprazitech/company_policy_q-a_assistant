import logging

from app.core.config import load_settings
from app.rag.citations import REFUSAL

logger = logging.getLogger("company_policy_assistant")

SYSTEM_PROMPT = (
    "Answer ONLY using the provided context. Do not use any outside knowledge.\n"
    "If the context does not contain the answer, output exactly this sentence and nothing else:\n"
    f"{REFUSAL}\n"
    "Do not add a CITATIONS block when you refuse.\n"
    "Otherwise answer in plain language, then end with a machine-parseable block:\n"
    "CITATIONS:\n"
    '- doc_id: <doc_id>, section: <section>, quote: "<verbatim sentence copied from the chunk>"\n'
    "Use one line per fact you rely on. Cite as [<doc_id>, section <N>] using the section "
    "number from the chunk heading. Copy each quote from that chunk. Do not cite chunks you do not use."
)


class LLMError(Exception):
    """Model call failed. Message must not include the key or the prompt."""


def generate(context: list[dict], question: str) -> str:
    settings = load_settings()
    user_message = _user_message(context, question)
    try:
        from groq import Groq

        client = Groq(api_key=settings.groq_api_key, timeout=45.0)
        completion = client.chat.completions.create(
            model=settings.llm_model,
            temperature=0.0,
            max_tokens=500,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": user_message},
            ],
        )
        text = completion.choices[0].message.content
    except Exception:
        logger.error("LLMError")
        raise LLMError("LLM request failed")
    if not text or not str(text).strip():
        logger.error("LLMError")
        raise LLMError("LLM request failed")
    return str(text)


def _user_message(context: list[dict], question: str) -> str:
    blocks = ["Context:"]
    for chunk in context:
        blocks.append(f"[doc_id={chunk['doc_id']}, section={chunk['section']}]")
        blocks.append(chunk["text"])
    blocks.append("")
    blocks.append("Question:")
    blocks.append(question)
    return "\n".join(blocks)
