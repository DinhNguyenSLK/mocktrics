"""OpenAI-compatible 9Router calls with local structured output validation."""

import json
from time import perf_counter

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


class Message(BaseModel):
    content: str


class Choice(BaseModel):
    message: Message


class Completion(BaseModel):
    choices: list[Choice] = Field(min_length=1)
    usage: Usage | None = None


class Router:
    def __init__(self, settings: ModelSettings, client: httpx.Client):
        self.settings = settings
        self.client = client

    def _request(self, text: str, schema: type[BaseModel], task: str) -> Completion:
        url = str(self.settings.openai_base_url).rstrip("/") + "/chat/completions"
        instruction = (
            task
            + "\nReturn only JSON conforming to "
            + json.dumps(schema.model_json_schema())
        )
        response = self.client.post(
            url,
            headers={
                "Authorization": f"Bearer {self.settings.openai_api_key.get_secret_value()}"
            },
            timeout=self.settings.model_timeout_seconds,
            follow_redirects=False,
            json={
                "model": self.settings.flight_model,
                "messages": [
                    {"role": "system", "content": instruction},
                    {"role": "user", "content": text},
                ],
                "response_format": {"type": "json_object"},
            },
        )
        response.raise_for_status()
        return Completion.model_validate_json(response.content)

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

    def _generate[T: BaseModel](
        self, run: Run, text: str, schema: type[T], task: str, fields: tuple[str, ...]
    ) -> T:
        started = perf_counter()
        usage = None
        status = "error"
        try:
            completion = self._request(text, schema, task)
            usage = completion.usage
            output = schema.model_validate_json(
                completion.choices[0].message.content, strict=True
            )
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
