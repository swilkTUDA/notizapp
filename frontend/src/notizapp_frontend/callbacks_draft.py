"""Dash callbacks for the editor modal draft checklist (issue #23).

Wires the pattern-matching draft item buttons, text inputs, and checkboxes
from ``modals.py`` to the pure helpers in ``draft_helpers.py`` and the
``draft-items-store`` component. Text and checkbox inputs are deliberately
registered as ``State`` (never ``Input``) so typing or ticking inside the
modal never triggers a row re-render and never loses input focus.

Pure Python per ADR-0003: no JavaScript, no imports from ``notizapp_backend``.
"""

from collections.abc import Mapping, Sequence
from typing import Any, Final

import dash_bootstrap_components as dbc
from dash import ALL, Dash, Input, Output, State, ctx
from dash.exceptions import PreventUpdate

from notizapp_frontend.draft_helpers import (
    add_draft_item,
    move_draft_item,
    remove_draft_item,
    sync_draft_inputs,
)
from notizapp_frontend.modals import render_draft_items

ADD_DRAFT_ITEM_BTN_ID: Final = "add-draft-item-btn"
DRAFT_ITEMS_STORE_ID: Final = "draft-items-store"
EDITOR_CHECKLIST_ITEMS_ID: Final = "editor-checklist-items"
DRAFT_ITEM_UP_TYPE: Final = "draft-item-up"
DRAFT_ITEM_DOWN_TYPE: Final = "draft-item-down"
DRAFT_ITEM_REMOVE_TYPE: Final = "draft-item-remove"
DRAFT_ITEM_TEXT_TYPE: Final = "draft-item-text"
DRAFT_ITEM_CHECK_TYPE: Final = "draft-item-check"


def mutate_draft_items(
    triggered_id: Any,
    items: list[dict[str, Any]],
    texts: list[str | None],
    checks: list[bool | None],
) -> list[dict[str, Any]]:
    """Apply the triggered draft checklist action after syncing UI inputs.

    Always synchronizes the latest unsaved ``texts``/``checks`` via
    ``sync_draft_inputs`` first, then handles ``add-draft-item-btn``,
    ``draft-item-up``, ``draft-item-down``, and ``draft-item-remove``
    triggers. Unrecognized, ``None``, or malformed triggers return the
    synced list unchanged.
    """
    synced = sync_draft_inputs(items, texts, checks)

    if triggered_id == ADD_DRAFT_ITEM_BTN_ID:
        return add_draft_item(synced)

    if isinstance(triggered_id, Mapping):
        action_type = triggered_id.get("type")
        raw_target = triggered_id.get("index")
        if isinstance(raw_target, int) and not isinstance(raw_target, bool):
            if action_type == DRAFT_ITEM_UP_TYPE:
                return move_draft_item(synced, raw_target, -1)
            if action_type == DRAFT_ITEM_DOWN_TYPE:
                return move_draft_item(synced, raw_target, 1)
            if action_type == DRAFT_ITEM_REMOVE_TYPE:
                return remove_draft_item(synced, raw_target)

    return synced


def _has_positive_click(triggered: Sequence[Mapping[str, Any]] | None) -> bool:
    """Return True only when the trigger carries a strictly positive click count.

    Re-renders of ``editor-checklist-items`` mount fresh pattern-matching
    buttons whose ``ctx.triggered`` entries have ``value=0`` or ``None``;
    checking the trigger value (not raw ``n_clicks`` arguments) reliably
    ignores those zero-click renders.
    """
    if not triggered:
        return False
    value = triggered[0].get("value")
    return isinstance(value, int) and not isinstance(value, bool) and value > 0


def _handle_draft_mutation(
    _add_clicks: int | None,
    _up_clicks: list[int | None] | None,
    _down_clicks: list[int | None] | None,
    _remove_clicks: list[int | None] | None,
    draft_items: list[dict[str, Any]] | None,
    texts: list[str | None] | None,
    checks: list[bool | None] | None,
) -> list[dict[str, Any]]:
    """Callback handler writing ``draft-items-store.data``."""
    if ctx.triggered_id is None or not _has_positive_click(ctx.triggered):
        raise PreventUpdate
    current_items: list[dict[str, Any]] = draft_items if isinstance(draft_items, list) else []
    current_texts: list[str | None] = texts if isinstance(texts, list) else []
    current_checks: list[bool | None] = checks if isinstance(checks, list) else []
    return mutate_draft_items(
        ctx.triggered_id,
        current_items,
        current_texts,
        current_checks,
    )


def _render_draft_checklist(
    draft_items: list[dict[str, Any]] | None,
) -> list[dbc.InputGroup]:
    """Callback handler rendering ``editor-checklist-items.children``."""
    current_items: list[dict[str, Any]] = draft_items if isinstance(draft_items, list) else []
    return render_draft_items(current_items)


def register_draft_callbacks(app: Dash) -> None:
    """Register the draft checklist mutation and render callbacks on `app`.

    Registers exactly two callbacks:

    1. A mutation callback writing ``draft-items-store.data``
       (``allow_duplicate=True``, ``prevent_initial_call=True``) triggered by
       the add/up/down/remove buttons, reading the store plus the text and
       check inputs strictly as ``State`` to prevent focus loss.
    2. A render callback mapping ``draft-items-store.data`` to
       ``editor-checklist-items.children`` via ``render_draft_items``.
    """
    app.callback(
        Output(DRAFT_ITEMS_STORE_ID, "data", allow_duplicate=True),
        [
            Input(ADD_DRAFT_ITEM_BTN_ID, "n_clicks"),
            Input({"type": DRAFT_ITEM_UP_TYPE, "index": ALL}, "n_clicks"),
            Input({"type": DRAFT_ITEM_DOWN_TYPE, "index": ALL}, "n_clicks"),
            Input({"type": DRAFT_ITEM_REMOVE_TYPE, "index": ALL}, "n_clicks"),
        ],
        [
            State(DRAFT_ITEMS_STORE_ID, "data"),
            State({"type": DRAFT_ITEM_TEXT_TYPE, "index": ALL}, "value"),
            State({"type": DRAFT_ITEM_CHECK_TYPE, "index": ALL}, "value"),
        ],
        prevent_initial_call=True,
    )(_handle_draft_mutation)

    app.callback(
        Output(EDITOR_CHECKLIST_ITEMS_ID, "children"),
        Input(DRAFT_ITEMS_STORE_ID, "data"),
    )(_render_draft_checklist)
