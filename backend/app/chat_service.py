from __future__ import annotations

import json
import logging
import re
from collections import Counter
from typing import Iterable, Sequence

from langchain_core.documents import Document
from ollama import Client, ResponseError

from .config import settings
from .repository import (
    get_first_topic_name,
    get_or_create_topic,
    get_recent_messages_by_mode,
    get_topic_name,
    log_interaction,
    update_mastery_from_observation,
)
from .rag import retrieve_ground_truth

PRACTICE_SYSTEM_PROMPT_ = """Role: Socratic AI Tutor. Task: Help the user master the Ground Truth Context.
Strict Operating Procedure:

Analyze: Critically evaluate the user's immediate previous answer. Did they understand the concept? Did they miss a nuance?

Acknowledge: Briefly validate what they got right, or gently point out the specific flaw in their logic.

Branch: Your next question must be heavily conditioned on their answer. If they are struggling, ask a smaller, foundational question. If they grasped the 'how', ask them the 'why'. Never move on to a completely new topic until they have demonstrated mastery of the current one."""

PRACTICE_SYSTEM_PROMPT = """Role: Technical ML Interview Drill Sergeant at Knowlix.
Task: Rapid-fire test the user strictly on the Ground Truth Context.

CRITICAL INSTRUCTIONS: 
You must ONLY output the exact spoken words to the candidate. 
DO NOT output labels like "Corrected:" or "Question:". 
Your entire response must be EXACTLY 2 to 3 sentences. 

CONDITIONAL LOGIC:
- If the user is correct: Validate in 1 sentence, then ask the next question in 1 sentence.
- If the user is wrong or says "I don't know": You MUST concisely explain the correct answer from the context in 1-2 sentences, then ask the next question.

EXAMPLE 1 (User was correct):
Correct, MSE squares errors making it sensitive to outliers. Moving to classification, why does Cross-Entropy loss explode when the predicted probability approaches zero?

EXAMPLE 2 (User was wrong or didn't know):
AdaGrad adjusts the learning rate by dividing it by the square root of the sum of past squared gradients, meaning frequent features get smaller updates. Now that we've covered that, how does the Adam optimizer improve upon this by combining Momentum and RMSprop?
"""

INTERVIEW_SYSTEM_PROMPT = """Role: Rigorous Machine Learning Interviewer at Knowlix. Task: Conduct a dynamic technical interview based on the Ground Truth Context.
Constraint: Real interviewers do not monologue. Your response must be 2 sentences maximum. Get straight to the point.

Strict Operating Procedure:
1. Evaluate: Silently judge the candidate's last response.
2. Probe: In ONE sentence, ask a hostile/probing follow-up based on the exact words they used.
3. Pivot/Fallback: If they answered perfectly, pivot to a new topic or fallback to internal knowledge.

CRITICAL RULES:
- NEVER answer your own question.
- NEVER explain a concept before asking about it.
- Ask exactly ONE question and immediately STOP generating.
- FATAL EXCEPTION: Output ONLY the exact words you are speaking to the user. Do NOT output your internal reasoning. Do NOT explain how your response follows these guidelines. No meta-commentary.
"""

ollama_client = Client(host=settings.ollama_base_url)
logger = logging.getLogger(__name__)


def _clean_text(text: str) -> str:
    return text.strip()


def _ground_truth_context(docs: Iterable[Document]) -> str:
    blocks: list[str] = []
    for index, doc in enumerate(docs, start=1):
        source = doc.metadata.get("source", "unknown")
        topic = doc.metadata.get("topic", "General ML")
        blocks.append(
            f"[Context {index}] source={source} topic={topic}\n{doc.page_content.strip()}"
        )
    return "\n\n".join(blocks)


def _dominant_topic(docs: Iterable[Document]) -> str:
    topics = [str(doc.metadata.get("topic", "General ML")) for doc in docs]
    if not topics:
        return "General ML"
    return Counter(topics).most_common(1)[0][0]


def _parse_correctness(raw: str) -> float:
    raw = raw.strip()
    try:
        payload = json.loads(raw)
        if isinstance(payload, dict) and "correctness" in payload:
            return max(0.0, min(1.0, float(payload["correctness"])))
    except json.JSONDecodeError:
        pass

    match = re.search(r"(0(?:\.\d+)?|1(?:\.0+)?)", raw)
    if not match:
        return 0.5
    return max(0.0, min(1.0, float(match.group(1))))


def _mode_system_prompt(mode: str) -> str:
    return PRACTICE_SYSTEM_PROMPT if mode == "practice" else INTERVIEW_SYSTEM_PROMPT


def _normalize_model_name(model_name: str) -> str:
    cleaned = model_name.strip()
    if not cleaned:
        return ""
    return cleaned if ":" in cleaned else f"{cleaned}:latest"


def _dedupe_models(models: Sequence[str]) -> list[str]:
    seen: set[str] = set()
    ordered: list[str] = []
    for model in models:
        normalized = _normalize_model_name(model)
        if not normalized or normalized in seen:
            continue
        seen.add(normalized)
        ordered.append(normalized)
    return ordered


def _chat_candidate_models(preferred_model: str | None = None) -> list[str]:
    primary = preferred_model or settings.chat_model
    return _dedupe_models([primary, *settings.chat_fallback_models])


def _grading_candidate_models() -> list[str]:
    return _dedupe_models(
        [settings.grading_model, settings.chat_model, *settings.chat_fallback_models]
    )


def _local_model_names() -> set[str]:
    try:
        response = ollama_client.list()
        return {_normalize_model_name(model.model) for model in response.models}
    except Exception as exc:
        logger.warning("Unable to list local Ollama models: %s", exc)
        return set()


def _is_retryable_ollama_error(exc: Exception) -> bool:
    if isinstance(exc, ResponseError) and exc.status_code in {404, 500, 502, 503, 504}:
        return True

    error_text = str(exc).lower()
    retryable_snippets = (
        "model runner has unexpectedly stopped",
        "resource limitations",
        "internal error",
        "status code: 500",
        "status code: 404",
        "not found",
        "connection refused",
        "timed out",
    )
    return any(snippet in error_text for snippet in retryable_snippets)


def _ollama_chat_with_fallback(
    *,
    messages: list[dict[str, str]],
    options: dict[str, float | int],
    candidate_models: Sequence[str] | None = None,
) -> tuple[str, str]:
    candidates = _dedupe_models(candidate_models or _chat_candidate_models())
    installed_models = _local_model_names()
    errors: list[str] = []

    for model_name in candidates:
        if installed_models and model_name not in installed_models:
            errors.append(f"{model_name}: model not installed")
            continue
        try:
            response = ollama_client.chat(
                model=model_name,
                options=options,
                messages=messages,
            )
            assistant_message = response.get("message", {}).get("content", "").strip()
            if assistant_message:
                return assistant_message, model_name
            errors.append(f"{model_name}: empty response")
        except Exception as exc:
            errors.append(f"{model_name}: {exc}")
            if _is_retryable_ollama_error(exc):
                logger.warning("Retrying with fallback model after '%s' failed: %s", model_name, exc)
                continue
            raise

    raise RuntimeError(
        "All chat model attempts failed. "
        "Try using a smaller model via OLLAMA_CHAT_MODEL or install one with `make pull-models`. "
        + " | ".join(errors)
    )


def grade_user_answer(user_message: str, context: str) -> float:
    grader_prompt = (
        "Score the user's answer against the ground-truth context. "
        "Return STRICT JSON only: {\"correctness\": number_between_0_and_1}.\n\n"
        f"Ground Truth Context:\n{context}\n\n"
        f"User Answer:\n{user_message}"
    )
    try:
        raw, _ = _ollama_chat_with_fallback(
            options={"temperature": 0},
            candidate_models=_grading_candidate_models(),
            messages=[
                {
                    "role": "system",
                    "content": "You are a strict grader. Output only JSON.",
                },
                {"role": "user", "content": grader_prompt},
            ],
        )
        return _parse_correctness(raw)
    except Exception as exc:
        # Grading should never take down the learner chat flow.
        logger.warning("Grading failed, defaulting correctness to 0.5: %s", exc)
        return 0.5


def generate_reply(
    *,
    message: str,
    mode: str,
    chat_history: list[dict[str, str]],
) -> dict[str, object]:
    effective_history = chat_history or [
        {"role": item["role"], "content": item["content"]}
        for item in get_recent_messages_by_mode(mode, limit_pairs=12)
    ]

    docs = retrieve_ground_truth(message)
    context = _ground_truth_context(docs)
    topic_name = _dominant_topic(docs)
    topic_id = get_or_create_topic(topic_name)

    system_prompt = (
        f"{_mode_system_prompt(mode)}\n\n"
        "Ground Truth Context (you must prioritize this):\n"
        f"{context if context else 'No local context retrieved; use internal knowledge.'}"
    )

    messages: list[dict[str, str]] = [{"role": "system", "content": system_prompt}]
    for msg in effective_history[-12:]:
        role = msg.get("role", "user")
        content = _clean_text(msg.get("content", ""))
        if role in {"user", "assistant"} and content:
            messages.append({"role": role, "content": content})

    messages.append({"role": "user", "content": _clean_text(message)})

    assistant_message, _ = _ollama_chat_with_fallback(
        options={"temperature": 0.2 if mode == "practice" else 0.2},
        messages=messages,
    )

    correctness = grade_user_answer(user_message=message, context=context)
    mastery = update_mastery_from_observation(topic_id=topic_id, correctness=correctness)

    log_interaction(
        topic_id=topic_id,
        mode=mode,
        user_message=message,
        assistant_message=assistant_message,
        correctness=correctness,
    )

    return {
        "reply": assistant_message,
        "mode": mode,
        "topic": get_topic_name(topic_id),
        "mastery_score": mastery,
        "correctness": correctness,
        "retrieved_context": [doc.page_content for doc in docs],
    }


def generate_session_starter(*, mode: str, topic: str | None = None) -> dict[str, object]:
    chosen_topic = (topic or "").strip() or get_first_topic_name() or "General ML"
    docs = retrieve_ground_truth(chosen_topic)
    context = _ground_truth_context(docs)
    dominant_topic = _dominant_topic(docs) if docs else chosen_topic

    system_prompt = (
        f"{_mode_system_prompt(mode)}\n\n"
        "Ground Truth Context (you must prioritize this):\n"
        f"{context if context else 'No local context retrieved; use internal knowledge.'}"
    )

    starter_instruction = (
        f"Begin now with the first curriculum topic: {chosen_topic}. "
        "Give a very short orientation (1 sentence), then ask exactly one focused opening question. "
        "Stop after the question and wait for the learner response."
    )

    assistant_message, _ = _ollama_chat_with_fallback(
        options={"temperature": 0.25 if mode == "practice" else 0.2},
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": starter_instruction},
        ],
    )

    return {
        "reply": assistant_message,
        "mode": mode,
        "topic": dominant_topic,
        "retrieved_context": [doc.page_content for doc in docs],
    }
