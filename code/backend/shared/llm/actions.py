"""The canonical AI-action catalog (ADR-015).

ONE enum of the named LLM-backed operations the product runs. Every feature that
reasons about "an AI action" references this single set rather than its own ad-hoc
strings, so the per-action LLM config (FR-14), per-action analytics (FR-13), and the
``ai_edit`` action (FR-19) can never drift apart.

The ids are ``snake_case`` and are **stable persistence + config keys** — they are the
keys of the ``llm_action_config`` overrides on the settings row and (later) the analytics
rows. Treat them as immutable: a rename is a data migration, not an edit here. Display
labels are a UI concern, decoupled from these ids.

The set is **closed for v1** (ADR-015): adding an action is an explicit change here, after
which settings / analytics / resolution pick it up by iterating the enum.
"""

from __future__ import annotations

from enum import StrEnum


class LLMAction(StrEnum):
    """The five canonical AI actions (ADR-015).

    ``StrEnum`` so a member compares/serializes as its id (``LLMAction.filter ==
    "filter"``), which keeps it usable directly as a JSON/config key without unwrapping
    ``.value`` everywhere.
    """

    filter = "filter"  # FR-04 relevance gate, incl. the import triage pass
    extract = "extract"  # FR-05 structured extraction
    research = "research"  # FR-06 company + position research brief
    draft = "draft"  # FR-07 tailored reply draft
    ai_edit = "ai_edit"  # FR-19 instruction-driven conversation edit


# The action ids as plain strings, in catalog order — handy for validating an
# incoming config key and for iterating the catalog in settings/analytics.
ACTION_IDS: tuple[str, ...] = tuple(action.value for action in LLMAction)


def is_valid_action(action: str) -> bool:
    """True when ``action`` is one of the canonical catalog ids (ADR-015)."""
    return action in ACTION_IDS
