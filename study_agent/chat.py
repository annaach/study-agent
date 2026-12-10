"""Клиент языковой модели (Chat Completions API) и управление историей чата."""

from dataclasses import dataclass
import os
from typing import Dict, List, Mapping, Optional
import httpx
from urllib.parse import urlsplit

DEFAULT_LLM_TIMEOUT = 30.0
SYSTEM_PROMPT = (
    "Ты — Study-agent, дружелюбный и практичный помощник по учёбе. "
    "Помогай студенту планировать подготовку, разбирать сложные темы, "
    "составлять планы выполнения заданий и готовиться к зачётам и экзаменам. "
    "Отвечай чётко, структурированно и по делу."
)


class LlmError(Exception):
    """Ошибка конфигурации, сети или формата ответа языковой модели."""


@dataclass(frozen=True)
class LlmConfig:
    """Настройки подключения к Chat Completions API."""

    base_url: str
    model: str
    api_key: str
    timeout: float = DEFAULT_LLM_TIMEOUT

    @classmethod
    def from_env(
        cls,
        env: Optional[Mapping[str, str]] = None,
        timeout: float = DEFAULT_LLM_TIMEOUT,
    ) -> "LlmConfig":
        """Прочитать и проверить настройки LLM из переменных окружения."""
        source = env if env is not None else os.environ
        base_url = source.get("LLM_BASE_URL", "").strip()
        model = source.get("LLM_MODEL", "").strip()
        api_key = source.get("LLM_API_KEY", "").strip()

        missing = []
        if not base_url:
            missing.append("LLM_BASE_URL")
        if not model:
            missing.append("LLM_MODEL")
        if not api_key:
            missing.append("LLM_API_KEY")

        if missing:
            vars_str = ", ".join(missing)
            raise LlmError(f"Не заданы настройки LLM: {vars_str}.")

        endpoint = build_chat_completions_url(base_url)
        try:
            parts = urlsplit(endpoint)
            _ = parts.port
            parsed_url = httpx.URL(endpoint)
        except (ValueError, httpx.InvalidURL) as exc:
            raise LlmError(
                "Некорректный адрес LLM_BASE_URL: проверьте формат URL."
            ) from exc

        if (
            parts.scheme not in {"http", "https"}
            or not parts.hostname
            or any(ch.isspace() for ch in parts.netloc)
            or not parsed_url.host
        ):
            raise LlmError(
                "Некорректный адрес LLM_BASE_URL: URL должен начинаться "
                "с 'http://' или 'https://' и содержать хост."
            )

        if timeout <= 0:
            raise LlmError("Таймаут запроса к LLM должен быть положительным.")

        return cls(
            base_url=base_url,
            model=model,
            api_key=api_key,
            timeout=timeout,
        )


def build_chat_completions_url(base_url: str) -> str:
    """Сформировать URL эндпоинта Chat Completions."""
    clean = base_url.strip().rstrip("/")
    if clean.endswith("/chat/completions"):
        return clean
    return f"{clean}/chat/completions"


def request_chat_completion(
    config: LlmConfig,
    messages: List[Dict[str, str]],
    transport: Optional[httpx.BaseTransport] = None,
) -> str:
    """Отправить запрос к Chat Completions API и вернуть текст ответа модели."""
    url = build_chat_completions_url(config.base_url)
    headers = {
        "Authorization": f"Bearer {config.api_key}",
        "Content-Type": "application/json",
    }
    body = {
        "model": config.model,
        "messages": messages,
    }

    try:
        with httpx.Client(
            timeout=config.timeout,
            verify=True,
            transport=transport,
        ) as client:
            response = client.post(url, headers=headers, json=body)
            response.raise_for_status()
    except httpx.TimeoutException as exc:
        raise LlmError("Превышено время ожидания ответа от языковой модели.") from exc
    except httpx.InvalidURL as exc:
        raise LlmError(
            "Некорректный адрес LLM_BASE_URL: проверьте формат URL."
        ) from exc
    except httpx.HTTPStatusError as exc:
        raise LlmError(
            f"Сервер языковой модели вернул ошибку HTTP {exc.response.status_code}."
        ) from exc
    except httpx.RequestError as exc:
        raise LlmError(
            f"Сетевая ошибка при обращении к языковой модели: {exc}"
        ) from exc

    try:
        payload = response.json()
    except (ValueError, UnicodeDecodeError) as exc:
        raise LlmError("Не удалось разобрать JSON-ответ языковой модели.") from exc

    if not isinstance(payload, dict):
        raise LlmError("Некорректный формат ответа языковой модели: ожидался объект.")

    choices = payload.get("choices")
    if not isinstance(choices, list) or not choices:
        raise LlmError("В ответе языковой модели отсутствует список 'choices'.")

    first_choice = choices[0]
    if not isinstance(first_choice, dict):
        raise LlmError("Некорректный элемент в списке 'choices' ответа модели.")

    message = first_choice.get("message")
    if not isinstance(message, dict):
        raise LlmError("В ответе языковой модели отсутствует объект 'message'.")

    content = message.get("content")
    if not isinstance(content, str) or not content.strip():
        raise LlmError("Языковая модель вернула пустой или некорректный ответ.")

    return content.strip()


class ChatSession:
    """Управление диалогом и историей сообщений в оперативной памяти."""

    def __init__(
        self,
        system_prompt: str = SYSTEM_PROMPT,
        transport: Optional[httpx.BaseTransport] = None,
    ) -> None:
        self._system_prompt = system_prompt
        self._transport = transport
        self._history: List[Dict[str, str]] = []

    @property
    def history(self) -> List[Dict[str, str]]:
        """Копия сохранённой истории диалога (пары user/assistant)."""
        return [dict(item) for item in self._history]

    def clear(self) -> None:
        """Очистить историю диалога."""
        self._history.clear()

    def build_messages(self, user_text: str) -> List[Dict[str, str]]:
        """Собрать список сообщений: system + история + текущая реплика."""
        messages: List[Dict[str, str]] = [
            {"role": "system", "content": self._system_prompt}
        ]
        messages.extend(dict(item) for item in self._history)
        messages.append({"role": "user", "content": user_text})
        return messages

    def send(
        self,
        user_text: str,
        config: Optional[LlmConfig] = None,
    ) -> str:
        """Отправить реплику модели и сохранить обмен при успешном ответе."""
        clean_text = user_text.strip()
        if not clean_text:
            raise ValueError("Сообщение не может быть пустым.")

        active_config = config if config is not None else LlmConfig.from_env()
        messages = self.build_messages(clean_text)
        reply = request_chat_completion(
            config=active_config,
            messages=messages,
            transport=self._transport,
        )

        self._history.append({"role": "user", "content": clean_text})
        self._history.append({"role": "assistant", "content": reply})
        return reply
