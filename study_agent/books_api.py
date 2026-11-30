"""Клиент для поиска книг через Open Library Search API."""

from dataclasses import dataclass
from typing import List, Optional
import httpx

OPEN_LIBRARY_SEARCH_URL = "https://openlibrary.org/search.json"
DEFAULT_LIMIT = 5
DEFAULT_TIMEOUT = 10.0
MAX_QUERY_LENGTH = 200


class BookApiError(Exception):
    """Ошибка сетевого взаимодействия или формата ответа API."""


@dataclass(frozen=True)
class BookInfo:
    """Краткая информация о найденной книге."""

    title: str
    authors: List[str]
    year: Optional[int]


def search_books(
    query: str,
    limit: int = DEFAULT_LIMIT,
    timeout: float = DEFAULT_TIMEOUT,
    transport: Optional[httpx.BaseTransport] = None,
) -> List[BookInfo]:
    """Выполнить HTTPS GET-запрос к Open Library и вернуть список книг."""
    clean_query = query.strip()
    if not clean_query:
        raise ValueError("Поисковый запрос не может быть пустым.")
    if len(clean_query) > MAX_QUERY_LENGTH:
        raise ValueError(
            f"Поисковый запрос слишком длинный (максимум {MAX_QUERY_LENGTH} символов)."
        )
    if limit <= 0:
        raise ValueError("Лимит результатов должен быть положительным числом.")

    params = {
        "q": clean_query,
        "limit": limit,
        "fields": "title,author_name,first_publish_year",
    }

    try:
        with httpx.Client(
            timeout=timeout,
            verify=True,
            transport=transport,
        ) as client:
            response = client.get(OPEN_LIBRARY_SEARCH_URL, params=params)
            response.raise_for_status()
    except httpx.TimeoutException as exc:
        raise BookApiError("Превышено время ожидания ответа от сервера.") from exc
    except httpx.HTTPStatusError as exc:
        raise BookApiError(
            f"Сервер вернул ошибку HTTP {exc.response.status_code}."
        ) from exc
    except httpx.RequestError as exc:
        raise BookApiError(f"Сетевая ошибка при обращении к API: {exc}") from exc

    try:
        payload = response.json()
    except (ValueError, UnicodeDecodeError) as exc:
        raise BookApiError("Не удалось разобрать JSON-ответ от сервера.") from exc

    if not isinstance(payload, dict) or not isinstance(payload.get("docs"), list):
        raise BookApiError("В ответе сервера отсутствует список книг 'docs'.")

    books: List[BookInfo] = []
    for item in payload["docs"]:
        if not isinstance(item, dict):
            raise BookApiError("Некорректный элемент в списке книг ответа API.")
        title = item.get("title")
        if not isinstance(title, str) or not title.strip():
            raise BookApiError("В ответе сервера отсутствует название книги 'title'.")

        authors_raw = item.get("author_name")
        authors = (
            [str(author).strip() for author in authors_raw if str(author).strip()]
            if isinstance(authors_raw, list)
            else []
        )

        year_raw = item.get("first_publish_year")
        year = (
            year_raw
            if isinstance(year_raw, int) and not isinstance(year_raw, bool)
            else None
        )

        books.append(BookInfo(title=title.strip(), authors=authors, year=year))

    return books
