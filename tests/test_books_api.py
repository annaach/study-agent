"""Тесты клиента Open Library API с подменой транспорта через MockTransport."""

import httpx
import pytest
from study_agent.books_api import BookApiError, BookInfo, search_books


def test_search_books_success() -> None:
    """Проверка метода, URL, параметров и обработки успешного ответа."""
    captured = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["method"] = request.method
        captured["url"] = str(request.url).split("?")[0]
        captured["params"] = dict(request.url.params)
        return httpx.Response(
            200,
            json={
                "docs": [
                    {
                        "title": "Learning Python",
                        "author_name": ["Mark Lutz"],
                        "first_publish_year": 1999,
                    }
                ]
            },
        )

    transport = httpx.MockTransport(handler)
    books = search_books("python", limit=2, transport=transport)

    assert captured["method"] == "GET"
    assert captured["url"] == "https://openlibrary.org/search.json"
    assert captured["params"] == {
        "q": "python",
        "limit": "2",
        "fields": "title,author_name,first_publish_year",
    }
    assert books == [
        BookInfo(title="Learning Python", authors=["Mark Lutz"], year=1999)
    ]


def test_search_books_timeout() -> None:
    """При таймауте выбрасывается BookApiError."""

    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timed out", request=request)

    transport = httpx.MockTransport(handler)
    with pytest.raises(BookApiError, match="время ожидания"):
        search_books("python", transport=transport)


def test_search_books_http_error() -> None:
    """При ошибочном HTTP-статусе выбрасывается BookApiError."""
    transport = httpx.MockTransport(
        lambda request: httpx.Response(503, json={"error": "unavailable"})
    )
    with pytest.raises(BookApiError, match="HTTP 503"):
        search_books("python", transport=transport)


def test_search_books_invalid_json() -> None:
    """При нечитаемом JSON выбрасывается BookApiError."""
    transport = httpx.MockTransport(
        lambda request: httpx.Response(200, content=b"not a json")
    )
    with pytest.raises(BookApiError, match="JSON"):
        search_books("python", transport=transport)


def test_search_books_missing_docs() -> None:
    """Если в JSON нет обязательного списка 'docs', выбрасывается BookApiError."""
    transport = httpx.MockTransport(
        lambda request: httpx.Response(200, json={"numFound": 1})
    )
    with pytest.raises(BookApiError, match="docs"):
        search_books("python", transport=transport)
