"""Pipeline orchestration layer (ADR-006).

The orchestrator is the coordination seam that wires the per-message pipeline
(extract → research → draft) across the otherwise self-contained features. It is
the ONE place allowed to depend on multiple features at once; the features
themselves never import each other.
"""
