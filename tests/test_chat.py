"""Тесты клиента языковой модели и управления контекстом чата."""

import json
from typing import Any, Dict, List
import httpx
import pytest
from study_agent.chat import (
    SYSTEM_PROMPT,
    ChatSession,
    LlmConfig,
    LlmError,
    request_chat_completion,
)

TEST_CONFIG = LlmConfig(
    base_url="https://example.com/v1",
    model="test-model",
    api_key="test-key",
)


def _ok_response(text: str) -> httpx.Response:
    return httpx.Response(
        200,
        json={"choices": [{"message": {"content": text}}]},
    )


def test_llm_config_from_env() -> None:
    """Чтение настроек из окружения и ошибка при отсутствующих переменных."""
    cfg = LlmConfig.from_env(
        {
            "LLM_BASE_URL": "https://example.com/v1",
            "LLM_MODEL": "qwen-test",
            "LLM_API_KEY": "secret",
        }
    )
    assert cfg.base_url == "https://example.com/v1"
    assert cfg.model == "qwen-test"
    assert cfg.api_key == "secret"

    with pytest.raises(LlmError, match="LLM_BASE_URL"):
        LlmConfig.from_env({})

    with pytest.raises(LlmError, match="LLM_BASE_URL"):
        LlmConfig.from_env(
            {
                "LLM_BASE_URL": "https://[",
                "LLM_MODEL": "m",
                "LLM_API_KEY": "k",
            }
        )


def test_chat_session_sends_model_and_keeps_context() -> None:
    """Проверка модели, сообщений, извлечения ответа и второго запроса с историей."""
    sent_bodies: List[Dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        sent_bodies.append(body)
        return _ok_response(f"Ответ {len(sent_bodies)}")

    session = ChatSession(transport=httpx.MockTransport(handler))

    reply1 = session.send("Первый вопрос", config=TEST_CONFIG)
    reply2 = session.send("Второй вопрос", config=TEST_CONFIG)

    assert reply1 == "Ответ 1"
    assert reply2 == "Ответ 2"

    assert sent_bodies[0] == {
        "model": "test-model",
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": "Первый вопрос"},
        ],
    }
    assert sent_bodies[1] == {
        "model": "test-model",
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": "Первый вопрос"},
            {"role": "assistant", "content": "Ответ 1"},
            {"role": "user", "content": "Второй вопрос"},
        ],
    }


def test_chat_session_clear_context() -> None:
    """После очистки истории системный промпт по-прежнему передаётся первым."""
    sent_messages: List[List[Dict[str, str]]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        sent_messages.append(body["messages"])
        return _ok_response("Ок")

    session = ChatSession(transport=httpx.MockTransport(handler))
    session.send("Старый вопрос", config=TEST_CONFIG)
    session.clear()
    assert session.history == []

    session.send("Новый вопрос", config=TEST_CONFIG)
    assert sent_messages[1] == [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": "Новый вопрос"},
    ]


def test_chat_session_empty_message_not_sent() -> None:
    """Пустые реплики не отправляются к API."""
    called = False

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal called
        called = True
        return _ok_response("Лишний ответ")

    session = ChatSession(transport=httpx.MockTransport(handler))
    with pytest.raises(ValueError, match="пустым"):
        session.send("   ", config=TEST_CONFIG)

    assert not called


def test_chat_session_preserves_history_on_timeout(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """При сбое API история до неудачного запроса сохраняется."""
    monkeypatch.setenv("LLM_BASE_URL", "https://example.com/v1")
    monkeypatch.setenv("LLM_MODEL", "test-model")
    monkeypatch.setenv("LLM_API_KEY", "test-key")

    step = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal step
        step += 1
        if step == 1:
            return _ok_response("Первый ответ")
        raise httpx.ReadTimeout("timed out", request=request)

    session = ChatSession(transport=httpx.MockTransport(handler))
    assert session.send("Первый вопрос") == "Первый ответ"

    with pytest.raises(LlmError, match="время ожидания"):
        session.send("Второй вопрос")

    assert session.history == [
        {"role": "user", "content": "Первый вопрос"},
        {"role": "assistant", "content": "Первый ответ"},
    ]


def test_chat_http_and_invalid_response_errors() -> None:
    """Ошибочный HTTP-статус и ответ без текста вызывают LlmError."""
    http_err_transport = httpx.MockTransport(
        lambda req: httpx.Response(500, json={"error": "server error"})
    )
    with pytest.raises(LlmError, match="HTTP 500"):
        request_chat_completion(
            TEST_CONFIG,
            [{"role": "user", "content": "Привет"}],
            transport=http_err_transport,
        )

    empty_payload = {"choices": [{"message": {"content": ""}}]}
    empty_text_transport = httpx.MockTransport(
        lambda req: httpx.Response(200, json=empty_payload)
    )
    with pytest.raises(LlmError, match="пустой"):
        request_chat_completion(
            TEST_CONFIG,
            [{"role": "user", "content": "Привет"}],
            transport=empty_text_transport,
        )
