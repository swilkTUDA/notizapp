"""Typed HTTP client for the Notizapp backend."""

from collections.abc import Mapping
from typing import Any, Final, Literal
from urllib.parse import quote

import httpx

from notizapp_frontend.models import (
    ApiValidationError,
    BackendUnavailableError,
    ChecklistItemDTO,
    NoteDTO,
    NoteNotFoundError,
)

__all__ = [
    "ApiValidationError",
    "BackendUnavailableError",
    "ChecklistItemDTO",
    "NoteDTO",
    "NoteNotFoundError",
    "NotizappClient",
]


class _UnsetType:
    """Sentinel distinguishing omitted optional arguments from explicit None."""


_UNSET: Final = _UnsetType()


def _extract_error_detail(response: httpx.Response) -> str:
    """Best-effort extraction of a human-readable error detail from an error response."""
    try:
        payload: Any = response.json()
    except ValueError:
        return response.text.strip() or f"HTTP {response.status_code}"

    if isinstance(payload, Mapping):
        detail = payload.get("detail")
        if isinstance(detail, str) and detail.strip():
            return detail
        if isinstance(detail, list):
            messages: list[str] = []
            for item in detail:
                if (
                    isinstance(item, Mapping)
                    and isinstance(item.get("msg"), str)
                    and item["msg"].strip()
                ):
                    messages.append(str(item["msg"]))
                else:
                    messages.append(str(item))
            if messages:
                return "; ".join(messages)

    return response.text.strip() or f"HTTP {response.status_code}"


def _parse_note_response(response: httpx.Response) -> NoteDTO:
    """Decode a single-note response body into a `NoteDTO`."""
    try:
        data: Any = response.json()
    except ValueError as exc:
        raise BackendUnavailableError("Backend returned invalid JSON") from exc
    if not isinstance(data, Mapping):
        raise BackendUnavailableError("Backend returned a non-object note payload")
    try:
        return NoteDTO.from_dict(data)
    except (KeyError, TypeError, ValueError) as exc:
        raise BackendUnavailableError(f"Backend returned malformed note payload: {exc}") from exc


def _parse_notes_response(response: httpx.Response) -> list[NoteDTO]:
    """Decode a list-notes response body into a list of `NoteDTO`."""
    try:
        data: Any = response.json()
    except ValueError as exc:
        raise BackendUnavailableError("Backend returned invalid JSON") from exc
    if not isinstance(data, list):
        raise BackendUnavailableError("Backend returned a non-list notes payload")
    notes: list[NoteDTO] = []
    for entry in data:
        if not isinstance(entry, Mapping):
            raise BackendUnavailableError("Backend returned a malformed note entry")
        try:
            notes.append(NoteDTO.from_dict(entry))
        except (KeyError, TypeError, ValueError) as exc:
            raise BackendUnavailableError(
                f"Backend returned malformed note payload: {exc}"
            ) from exc
    return notes


def _parse_labels_response(response: httpx.Response) -> list[str]:
    """Decode a list-labels response body into a list of label names."""
    try:
        data: Any = response.json()
    except ValueError as exc:
        raise BackendUnavailableError("Backend returned invalid JSON") from exc
    if not isinstance(data, list):
        raise BackendUnavailableError("Backend returned a non-list labels payload")
    labels: list[str] = []
    for entry in data:
        if isinstance(entry, str):
            labels.append(entry)
        elif isinstance(entry, Mapping):
            name = entry.get("name")
            if isinstance(name, str):
                labels.append(name)
            else:
                raise BackendUnavailableError("Backend returned a malformed label entry")
        else:
            raise BackendUnavailableError("Backend returned a malformed label entry")
    return labels


class NotizappClient:
    """Client for the backend API at `base_url`."""

    def __init__(
        self,
        base_url: str,
        timeout: float = 5.0,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self._timeout = timeout
        self._transport = transport

    def _request(
        self,
        method: str,
        path: str,
        json: dict[str, Any] | None = None,
        params: Mapping[str, str] | None = None,
    ) -> httpx.Response:
        """Perform one HTTP request and normalize transport/HTTP errors."""
        normalized_path = path if path.startswith("/") else f"/{path}"
        url = f"{self.base_url}{normalized_path}"
        try:
            with httpx.Client(
                timeout=self._timeout,
                transport=self._transport,
            ) as http_client:
                response = http_client.request(method, url, json=json, params=params)
        except httpx.RequestError as exc:
            raise BackendUnavailableError(f"Backend request failed: {exc}") from exc

        if response.status_code >= 500:
            raise BackendUnavailableError(
                f"Backend returned HTTP {response.status_code}: {_extract_error_detail(response)}"
            )
        if response.status_code == 404:
            raise NoteNotFoundError(_extract_error_detail(response))
        if response.status_code in (400, 422):
            raise ApiValidationError(_extract_error_detail(response))
        if response.is_error:
            raise BackendUnavailableError(
                f"Unexpected backend HTTP {response.status_code}: {_extract_error_detail(response)}"
            )
        return response

    def list_notes(
        self,
        q: str | None = None,
        label: str | None = None,
    ) -> list[NoteDTO]:
        """Return notes from the backend, optionally filtered by query text and label."""
        params: dict[str, str] = {}
        if q is not None:
            stripped_q = q.strip()
            if stripped_q:
                params["q"] = stripped_q
        if label is not None:
            stripped_label = label.strip()
            if stripped_label:
                params["label"] = stripped_label
        response = self._request("GET", "/api/v1/notes", params=params or None)
        return _parse_notes_response(response)

    def list_labels(self, q: str | None = None) -> list[str]:
        """Return available label names from the backend, optionally filtered by `q`."""
        params: dict[str, str] = {}
        if q is not None:
            stripped_q = q.strip()
            if stripped_q:
                params["q"] = stripped_q
        response = self._request("GET", "/api/v1/labels", params=params or None)
        return _parse_labels_response(response)

    def get_note(self, note_id: str) -> NoteDTO:
        """Return a single note by ID."""
        response = self._request("GET", f"/api/v1/notes/{quote(note_id, safe='')}")
        return _parse_note_response(response)

    def create_note(
        self,
        note_type: Literal["text", "checklist"],
        title: str,
        body: str | None = None,
        items: list[dict[str, Any]] | None = None,
        color: str | None = None,
        labels: list[str] | None = None,
    ) -> NoteDTO:
        """Create a text or checklist note."""
        payload: dict[str, Any] = {"note_type": note_type, "title": title}
        if body is not None:
            payload["body"] = body
        if items is not None:
            payload["items"] = items
        if color is not None:
            payload["color"] = color
        if labels is not None:
            payload["labels"] = labels
        response = self._request("POST", "/api/v1/notes", json=payload)
        return _parse_note_response(response)

    def update_note(
        self,
        note_id: str,
        title: str | None = None,
        body: str | _UnsetType | None = _UNSET,
        items: list[dict[str, Any]] | None = None,
        color: str | None = None,
        labels: list[str] | None = None,
    ) -> NoteDTO:
        """Apply a partial update; only explicitly provided fields are sent."""
        payload: dict[str, Any] = {}
        if title is not None:
            payload["title"] = title
        if not isinstance(body, _UnsetType):
            payload["body"] = body
        if items is not None:
            payload["items"] = items
        if color is not None:
            payload["color"] = color
        if labels is not None:
            payload["labels"] = labels
        response = self._request(
            "PATCH",
            f"/api/v1/notes/{quote(note_id, safe='')}",
            json=payload,
        )
        return _parse_note_response(response)

    def delete_note(self, note_id: str) -> None:
        """Delete a note by ID; the backend responds with 204 No Content."""
        self._request("DELETE", f"/api/v1/notes/{quote(note_id, safe='')}")

    def patch_item(
        self,
        note_id: str,
        item_id: str,
        is_checked: bool | None = None,
        text: str | None = None,
        position: int | None = None,
    ) -> NoteDTO:
        """Edit, toggle, or reorder a single checklist item."""
        payload: dict[str, Any] = {}
        if is_checked is not None:
            payload["is_checked"] = is_checked
        if text is not None:
            payload["text"] = text
        if position is not None:
            payload["position"] = position
        response = self._request(
            "PATCH",
            f"/api/v1/notes/{quote(note_id, safe='')}/items/{quote(item_id, safe='')}",
            json=payload,
        )
        return _parse_note_response(response)
