from __future__ import annotations

"""Unit tests for CassetteStore and _infer_service — no server required."""

from pathlib import Path

import pytest

from app.features.cassettes import CassetteStore, _infer_service


# ---------------------------------------------------------------------------
# _infer_service
# ---------------------------------------------------------------------------

def test_infer_service_openai():
    """api.openai.com maps to 'openai'."""
    assert _infer_service("https://api.openai.com/v1/chat/completions") == "openai"


def test_infer_service_stripe():
    """api.stripe.com maps to 'stripe'."""
    assert _infer_service("https://api.stripe.com/v1/charges") == "stripe"


def test_infer_service_unknown():
    """An unknown host maps to 'unknown'."""
    assert _infer_service("https://notaknownservice.example.com/foo") == "unknown"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_store(tmp_path: Path) -> CassetteStore:
    return CassetteStore(tmp_path)


def _save_openai(store: CassetteStore, url: str = "https://api.openai.com/v1/chat/completions", body: bytes = b"") -> str:
    return store.save(
        service="openai",
        method="POST",
        url=url,
        body=body,
        response_status=200,
        response_body={"choices": [{"message": {"content": "mocked"}}]},
        response_headers={"content-type": "application/json"},
    )


# ---------------------------------------------------------------------------
# save and find
# ---------------------------------------------------------------------------

def test_save_and_find(tmp_path: Path):
    """save() persists a cassette; find() retrieves it by the same signature."""
    store = _make_store(tmp_path)
    url = "https://api.openai.com/v1/chat/completions"
    body = b'{"model":"gpt-4o-mini"}'

    cassette_id = store.save(
        service="openai",
        method="POST",
        url=url,
        body=body,
        response_status=200,
        response_body={"choices": []},
        response_headers={},
    )

    found = store.find("POST", url, body)
    assert found is not None
    assert found["cassette_id"] == cassette_id
    assert found["service"] == "openai"
    assert found["response_status"] == 200


# ---------------------------------------------------------------------------
# find returns None for unknown
# ---------------------------------------------------------------------------

def test_find_returns_none_for_unknown(tmp_path: Path):
    """find() returns None when no cassette matches."""
    store = _make_store(tmp_path)
    result = store.find("GET", "https://api.openai.com/v1/models", b"")
    assert result is None


# ---------------------------------------------------------------------------
# play_count incremented
# ---------------------------------------------------------------------------

def test_play_count_incremented(tmp_path: Path):
    """find() increments play_count on the cassette file each call."""
    store = _make_store(tmp_path)
    url = "https://api.openai.com/v1/chat/completions"
    body = b'{"model":"gpt-4o"}'
    store.save("openai", "POST", url, body, 200, {"ok": True}, {})

    first = store.find("POST", url, body)
    assert first is not None
    assert first["play_count"] == 1

    second = store.find("POST", url, body)
    assert second is not None
    assert second["play_count"] == 2


# ---------------------------------------------------------------------------
# list
# ---------------------------------------------------------------------------

def test_list(tmp_path: Path):
    """list() returns entries for all saved cassettes."""
    store = _make_store(tmp_path)
    _save_openai(store)
    store.save(
        service="stripe",
        method="POST",
        url="https://api.stripe.com/v1/charges",
        body=b"",
        response_status=200,
        response_body={"id": "ch_1"},
        response_headers={},
    )

    cassettes = store.list()
    assert len(cassettes) == 2
    services = {c["service"] for c in cassettes}
    assert "openai" in services
    assert "stripe" in services


# ---------------------------------------------------------------------------
# list filter by service
# ---------------------------------------------------------------------------

def test_list_filter_by_service(tmp_path: Path):
    """list(service='openai') returns only openai cassettes."""
    store = _make_store(tmp_path)
    _save_openai(store)
    store.save(
        service="stripe",
        method="POST",
        url="https://api.stripe.com/v1/charges",
        body=b"",
        response_status=200,
        response_body={"id": "ch_1"},
        response_headers={},
    )

    cassettes = store.list(service="openai")
    assert len(cassettes) == 1
    assert cassettes[0]["service"] == "openai"


# ---------------------------------------------------------------------------
# delete
# ---------------------------------------------------------------------------

def test_delete(tmp_path: Path):
    """save then delete; find() returns None afterwards."""
    store = _make_store(tmp_path)
    url = "https://api.openai.com/v1/chat/completions"
    body = b'{"model":"gpt-4o-mini","delete":true}'
    cassette_id = store.save("openai", "POST", url, body, 200, {}, {})

    deleted = store.delete(cassette_id)
    assert deleted is True

    assert store.find("POST", url, body) is None


# ---------------------------------------------------------------------------
# delete nonexistent
# ---------------------------------------------------------------------------

def test_delete_nonexistent(tmp_path: Path):
    """delete() returns False for an unknown cassette_id."""
    store = _make_store(tmp_path)
    assert store.delete("nonexistentid12") is False


# ---------------------------------------------------------------------------
# clear_all
# ---------------------------------------------------------------------------

def test_clear_all(tmp_path: Path):
    """clear() without service filter deletes all cassettes and returns count."""
    store = _make_store(tmp_path)
    _save_openai(store, body=b"body1")
    _save_openai(store, body=b"body2")
    store.save("stripe", "POST", "https://api.stripe.com/v1/charges", b"", 200, {}, {})

    deleted = store.clear()
    assert deleted == 3
    assert store.list() == []


# ---------------------------------------------------------------------------
# clear by service
# ---------------------------------------------------------------------------

def test_clear_by_service(tmp_path: Path):
    """clear(service='openai') removes only openai cassettes; stripe survives."""
    store = _make_store(tmp_path)
    _save_openai(store, body=b"openai_body")
    stripe_id = store.save(
        service="stripe",
        method="POST",
        url="https://api.stripe.com/v1/charges",
        body=b"",
        response_status=200,
        response_body={"id": "ch_1"},
        response_headers={},
    )

    deleted = store.clear(service="openai")
    assert deleted == 1

    remaining = store.list()
    assert len(remaining) == 1
    assert remaining[0]["service"] == "stripe"
    assert remaining[0]["cassette_id"] == stripe_id


# ---------------------------------------------------------------------------
# stats
# ---------------------------------------------------------------------------

def test_stats(tmp_path: Path):
    """stats() has total, by_service, and cassettes_dir keys."""
    store = _make_store(tmp_path)
    _save_openai(store)

    s = store.stats()
    assert "total" in s
    assert "by_service" in s
    assert "cassettes_dir" in s
    assert s["total"] == 1
    assert s["by_service"]["openai"] == 1
