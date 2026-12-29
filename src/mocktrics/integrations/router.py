"""OpenAI-compatible 9Router calls with local structured output and tool-calling validation."""

import json
from time import perf_counter
from typing import Literal

import httpx
from pydantic import BaseModel, Field, ValidationError

from mocktrics.config import ModelSettings
from mocktrics.core.privacy import redact_pii
from mocktrics.core.trace import Run


class ModelError(RuntimeError):
    """Safe to report without leaking a provider response."""


class InvalidOutput(ModelError):
    """A structured answer did not satisfy the response contract."""


class Usage(BaseModel):
    prompt_tokens: int = Field(ge=0, strict=True)
    completion_tokens: int = Field(ge=0, strict=True)


class ToolCallFunction(BaseModel):
    name: str
    arguments: str = "{}"


class ToolCall(BaseModel):
    id: str
    type: Literal["function"] = "function"
    function: ToolCallFunction


class Message(BaseModel):
    content: str | None = None
    tool_calls: list[ToolCall] | None = None


class Choice(BaseModel):
    message: Message


class Completion(BaseModel):
    choices: list[Choice] = Field(min_length=1)
    usage: Usage | None = None


class ChatReply(BaseModel):
    content: str | None = None
    tool_calls: list[ToolCall] = Field(default_factory=list)


def _redact_messages(messages: list[dict]) -> tuple[list[dict], tuple[str, ...]]:
    sanitized: list[dict] = []
    fields: set[str] = set()
    for msg in messages:
        copied = dict(msg)
        content = copied.get("content")
        if copied.get("role") in {"user", "tool"} and isinstance(content, str) and content:
            safe = redact_pii(content)
            copied["content"] = safe.text
            fields.update(safe.fields)
        sanitized.append(copied)
    return sanitized, tuple(sorted(fields))


class Router:
    def __init__(self, settings: ModelSettings, client: httpx.Client):
        self.settings = settings
        self.client = client

    def _post(self, payload: dict) -> Completion:
        url = str(self.settings.openai_base_url).rstrip("/") + "/chat/completions"
        response = self.client.post(
            url,
            headers={
                "Authorization": f"Bearer {self.settings.openai_api_key.get_secret_value()}"
            },
            timeout=self.settings.model_timeout_seconds,
            follow_redirects=False,
            json=payload,
        )
        response.raise_for_status()
        return Completion.model_validate_json(response.content)

    def _request(self, text: str, schema: type[BaseModel], task: str) -> Completion:
        instruction = (
            task
            + "\nReturn only JSON conforming to "
            + json.dumps(schema.model_json_schema())
        )
        return self._post(
            {
                "model": self.settings.flight_model,
                "messages": [
                    {"role": "system", "content": instruction},
                    {"role": "user", "content": text},
                ],
                "response_format": {"type": "json_object"},
            }
        )

    def generate[T: BaseModel](
        self, run: Run, text: str, schema: type[T], *, task: str = ""
    ) -> T:
        safe = redact_pii(text)
        return self._generate(run, safe.text, schema, task, safe.fields)

    def generate_jd[T: BaseModel](
        self, run: Run, text: str, schema: type[T], *, task: str
    ) -> T:
        """Send only the job description without candidate PII processing."""
        return self._generate(run, text, schema, task, ())

    def chat_with_tools(
        self,
        run: Run,
        messages: list[dict],
        tools: list[dict],
        *,
        tool_choice: str | dict = "auto",
    ) -> ChatReply:
        """Send a bounded multi-turn chat request with OpenAI-compatible tool definitions."""
        safe_messages, fields = _redact_messages(messages)
        started = perf_counter()
        usage = None
        status = "error"
        payload: dict = {
            "model": self.settings.flight_model,
            "messages": safe_messages,
        }
        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = tool_choice
        try:
            completion = self._post(payload)
            usage = completion.usage
            msg = completion.choices[0].message
            reply = ChatReply(
                content=msg.content,
                tool_calls=list(msg.tool_calls or []),
            )
            status = "ok"
            return reply
        except httpx.HTTPStatusError as error:
            raise ModelError(
                f"Router returned HTTP {error.response.status_code}"
            ) from None
        except httpx.TimeoutException:
            raise ModelError("Router request timed out") from None
        except httpx.RequestError:
            raise ModelError("Router connection failed") from None
        except ValidationError:
            raise InvalidOutput("Invalid tool-calling response") from None
        finally:
            run.record(
                "model",
                status,
                started,
                fields=fields,
                prompt_tokens=usage.prompt_tokens if usage else None,
                completion_tokens=usage.completion_tokens if usage else None,
                cost_usd=self.settings.cost_usd(
                    usage.prompt_tokens, usage.completion_tokens
                )
                if usage
                else None,
            )

    def _generate[T: BaseModel](
        self, run: Run, text: str, schema: type[T], task: str, fields: tuple[str, ...]
    ) -> T:
        started = perf_counter()
        usage = None
        status = "error"
        try:
            completion = self._request(text, schema, task)
            usage = completion.usage
            content = completion.choices[0].message.content
            if not isinstance(content, str):
                raise InvalidOutput("Invalid structured response")
            output = schema.model_validate_json(content, strict=True)
            status = "ok"
            return output
        except httpx.HTTPStatusError as error:
            raise ModelError(
                f"Router returned HTTP {error.response.status_code}"
            ) from None
        except httpx.TimeoutException:
            raise ModelError("Router request timed out") from None
        except httpx.RequestError:
            raise ModelError("Router connection failed") from None
        except ValidationError:
            raise InvalidOutput("Invalid structured response") from None
        finally:
            run.record(
                "model",
                status,
                started,
                fields=fields,
                prompt_tokens=usage.prompt_tokens if usage else None,
                completion_tokens=usage.completion_tokens if usage else None,
                cost_usd=self.settings.cost_usd(
                    usage.prompt_tokens, usage.completion_tokens
                )
                if usage
                else None,
            )
