"""Robust extraction of a JSON document from a (possibly chatty) LLM response.

Models — especially "thinking"/chat models like Gemini — often wrap their JSON in
markdown code fences (```json … ```) or surround it with reasoning prose, which a
strict ``model_validate_json`` then rejects, forcing a retry or a degraded fallback.
Slicing from the first ``{`` to the last ``}`` (or ``[`` … ``]``) recovers the JSON
payload. Providers in strict JSON mode (e.g. Ollama with ``format=json``) return clean
JSON already; this only rescues the chattier ones.

Shared by every LLM-JSON use-case (classify, extract, research, draft) so they all
tolerate the same provider quirks.
"""

from __future__ import annotations


def _slice(text: str, open_ch: str, close_ch: str) -> str | None:
    start = text.find(open_ch)
    end = text.rfind(close_ch)
    if start != -1 and end != -1 and end > start:
        return text[start : end + 1]
    return None


def extract_json_text(raw: str) -> str:
    """Return the JSON object/array embedded in ``raw`` (fences/prose tolerated).

    Falls back to the stripped input when no braces are found, so a genuinely empty
    or malformed response still surfaces as a clear validation error upstream.
    """
    stripped = raw.strip()
    return _slice(stripped, "{", "}") or _slice(stripped, "[", "]") or stripped
