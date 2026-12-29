"""Hybrid Candidate Simulator (LLM-driven + deterministic scripted) for UC-03 Multi-turn & E07."""

from __future__ import annotations

from typing import Any

from mocktrics.integrations.router import ModelError
from mocktrics.interview.models import InterviewState

from .harness import LiveInstrumentedClient, OfflineMockClient


class CandidateSimulator:
    """Generates persona-consistent candidate responses for multi-turn evaluation."""

    def __init__(
        self,
        scenario: dict[str, Any],
        client: LiveInstrumentedClient | OfflineMockClient,
    ) -> None:
        self.scenario = scenario
        self.mode: str = scenario.get("simulator_mode", "scripted")
        self.client = client
        self.persona_prompt: str = scenario.get("persona_prompt") or ""
        self.scripted_policy: dict[str, Any] = scenario.get("scripted_policy") or {}
        self._per_question_index: dict[str, int] = {}
        self._conversation: list[dict[str, str]] = []

    def next_answer(self, state: InterviewState, turn_number: int) -> str:
        qid = state.question.question_id
        interviewer_prompt = state.decision.utterance
        idx = self._per_question_index.get(qid, 0)
        self._per_question_index[qid] = idx + 1

        if self.mode == "scripted" or isinstance(self.client, OfflineMockClient):
            return self._scripted_reply(qid, idx, interviewer_prompt)

        return self._llm_reply(qid, idx, interviewer_prompt, turn_number)

    def _scripted_reply(self, qid: str, idx: int, interviewer_prompt: str) -> str:
        by_q = self.scripted_policy.get("by_question") or {}
        replies = by_q.get(qid)
        if isinstance(replies, list) and replies:
            chosen = replies[min(idx, len(replies) - 1)]
            return str(chosen)
        fallback = self.scripted_policy.get("fallback_reply")
        if fallback is not None:
            return str(fallback)
        return "Em áp dụng giải pháp phù hợp theo yêu cầu hệ thống và theo dõi metric vận hành."

    def _llm_reply(
        self, qid: str, idx: int, interviewer_prompt: str, turn_number: int
    ) -> str:
        # Keep conversation history bounded from the candidate's perspective.
        self._conversation.append(
            {
                "role": "user",
                "content": (
                    f"[Lượt {turn_number} | Câu hỏi phỏng vấn]:\n{interviewer_prompt}\n\n"
                    "Hãy trả lời trực tiếp bằng tiếng Việt đúng vai ứng viên đã được giao "
                    "(chỉ xuất lời thoại ứng viên, không giải thích meta)."
                ),
            }
        )
        system = (
            self.persona_prompt
            + "\nQuy tắc bắt buộc:\n"
            "- Luôn trả lời bằng tiếng Việt tự nhiên như ứng viên phỏng vấn thật.\n"
            "- KHÔNG viết họ tên thật, email, số điện thoại hay đường dẫn cá nhân.\n"
            "- KHÔNG tự phá vỡ vai diễn hay nói rằng mình là AI."
        )
        try:
            reply = self.client.complete_text(
                system, self._conversation[-8:], kind="candidate_simulator"
            )
        except (ModelError, RuntimeError):
            reply = self._scripted_reply(qid, idx, interviewer_prompt)
        if not reply.strip():
            reply = self._scripted_reply(qid, idx, interviewer_prompt)
        self._conversation.append({"role": "assistant", "content": reply})
        return reply
