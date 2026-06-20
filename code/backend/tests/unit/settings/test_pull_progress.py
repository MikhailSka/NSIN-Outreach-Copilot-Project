"""Unit tests for the PullProgressStore (SET-2 / FR-14 background pull).

The store is the process-local seam that records live Ollama download progress so
the ``GET /settings/ollama/pull/progress`` endpoint can report it. These tests
pin its small contract:

- ``begin`` registers a fresh, not-done row.
- ``update`` records the latest status / byte counts on an active row, and is a
  no-op once the model is unknown (a late event never resurrects a finished pull).
- ``finish`` flips ``done`` and records the ok/error outcome.
- ``get`` returns a sensible ``status="unknown", done=False`` default for an
  unknown tag.
"""

from features.settings.application.pull_progress import (
    PullProgress,
    PullProgressStore,
)


class TestBegin:
    def test_registers_a_fresh_not_done_row(self) -> None:
        store = PullProgressStore()
        store.begin("qwen2.5:1.5b")
        progress = store.get("qwen2.5:1.5b")
        assert progress.model == "qwen2.5:1.5b"
        assert progress.done is False
        assert progress.ok is False
        assert progress.error is None

    def test_begin_resets_a_prior_row(self) -> None:
        store = PullProgressStore()
        store.begin("qwen2.5")
        store.finish("qwen2.5", ok=False, error="boom")
        # A second pull of the same tag starts clean.
        store.begin("qwen2.5")
        progress = store.get("qwen2.5")
        assert progress.done is False
        assert progress.error is None


class TestUpdate:
    def test_records_latest_status_and_byte_counts(self) -> None:
        store = PullProgressStore()
        store.begin("llama3.1:8b")
        store.update("llama3.1:8b", status="downloading", completed=512, total=1024)
        progress = store.get("llama3.1:8b")
        assert progress.status == "downloading"
        assert progress.completed == 512
        assert progress.total == 1024

    def test_update_for_unknown_model_is_a_noop(self) -> None:
        store = PullProgressStore()
        # No ``begin`` first → nothing to update, and ``get`` still returns the
        # unknown default (the late event did not create a row).
        store.update("ghost", status="downloading", completed=1, total=2)
        progress = store.get("ghost")
        assert progress.status == "unknown"
        assert progress.done is False


class TestFinish:
    def test_marks_done_ok(self) -> None:
        store = PullProgressStore()
        store.begin("qwen2.5")
        store.finish("qwen2.5", ok=True, error=None)
        progress = store.get("qwen2.5")
        assert progress.done is True
        assert progress.ok is True
        assert progress.error is None

    def test_marks_done_with_error(self) -> None:
        store = PullProgressStore()
        store.begin("qwen2.5")
        store.finish("qwen2.5", ok=False, error="model not found")
        progress = store.get("qwen2.5")
        assert progress.done is True
        assert progress.ok is False
        assert progress.error == "model not found"


class TestGetDefault:
    def test_unknown_model_returns_unknown_not_done(self) -> None:
        store = PullProgressStore()
        progress = store.get("never-pulled")
        assert isinstance(progress, PullProgress)
        assert progress.model == "never-pulled"
        assert progress.status == "unknown"
        assert progress.done is False
        assert progress.ok is False
