"""SearchOllamaCatalog use case (SET-2).

A PURE, in-memory search over a curated catalog of popular downloadable Ollama
library models. It backs the "Browse models" UI so a user can discover and pull
a model by name/size without leaving the app — no Ollama call, no network I/O.

The catalog is a hand-picked subset of the Ollama library kept in popularity
order (the order the UI renders). ``execute`` returns the whole catalog for a
blank/None query, otherwise a case-insensitive substring match over each model's
name OR description, preserving catalog order.
"""

from features.settings.domain.models import CatalogModel

# Curated, popularity-ordered subset of the Ollama library (SET-2). Sizes are the
# tags downloadable via ``ollama pull <name>:<size>``; an empty tuple means the
# model has no size variants (pull the bare name).
OLLAMA_CATALOG: tuple[CatalogModel, ...] = (
    CatalogModel(
        name="llama3.2",
        description="Meta's compact Llama 3.2, strong general chat.",
        sizes=("1b", "3b"),
    ),
    CatalogModel(
        name="llama3.1",
        description="Meta Llama 3.1, capable general-purpose model.",
        sizes=("8b", "70b"),
    ),
    CatalogModel(
        name="qwen2.5",
        description="Alibaba Qwen2.5, strong multilingual + reasoning.",
        sizes=("0.5b", "1.5b", "3b", "7b", "14b", "32b"),
    ),
    CatalogModel(
        name="qwen2.5-coder",
        description="Qwen2.5 tuned for code generation.",
        sizes=("1.5b", "7b", "14b", "32b"),
    ),
    CatalogModel(
        name="gemma2",
        description="Google Gemma 2, efficient open model.",
        sizes=("2b", "9b", "27b"),
    ),
    CatalogModel(
        name="phi3.5",
        description="Microsoft Phi-3.5, small but capable.",
        sizes=("3.8b",),
    ),
    CatalogModel(
        name="phi3",
        description="Microsoft Phi-3.",
        sizes=("3.8b", "14b"),
    ),
    CatalogModel(
        name="mistral",
        description="Mistral 7B, fast general model.",
        sizes=("7b",),
    ),
    CatalogModel(
        name="mistral-nemo",
        description="Mistral NeMo 12B, larger context.",
        sizes=("12b",),
    ),
    CatalogModel(
        name="mixtral",
        description="Mixtral 8x7B mixture-of-experts.",
        sizes=("8x7b",),
    ),
    CatalogModel(
        name="deepseek-r1",
        description="DeepSeek R1 reasoning model.",
        sizes=("1.5b", "7b", "8b", "14b", "32b"),
    ),
    CatalogModel(
        name="deepseek-coder-v2",
        description="DeepSeek Coder V2 for code.",
        sizes=("16b",),
    ),
    CatalogModel(
        name="codellama",
        description="Code Llama, a coder model for code generation.",
        sizes=("7b", "13b", "34b"),
    ),
    CatalogModel(
        name="llama3.2-vision",
        description="Llama 3.2 with image understanding.",
        sizes=("11b", "90b"),
    ),
    CatalogModel(
        name="llava",
        description="LLaVA multimodal vision model.",
        sizes=("7b", "13b"),
    ),
    CatalogModel(
        name="tinyllama",
        description="TinyLlama, ultra-light 1.1B.",
        sizes=("1.1b",),
    ),
    CatalogModel(
        name="smollm2",
        description="SmolLM2 tiny efficient models.",
        sizes=("135m", "360m", "1.7b"),
    ),
    CatalogModel(
        name="nomic-embed-text",
        description="High-quality text embedding model.",
        sizes=(),
    ),
)


class SearchOllamaCatalog:
    """Search the curated Ollama model catalog (SET-2 browse UI)."""

    def execute(self, query: str | None = None) -> tuple[CatalogModel, ...]:
        """Return matching catalog models, in popularity order.

        A blank/None ``query`` returns the whole catalog; otherwise it is a
        case-insensitive substring match over each model's ``name`` OR
        ``description``. Pure — no I/O.
        """
        if query is None or not query.strip():
            return OLLAMA_CATALOG
        needle = query.strip().lower()
        return tuple(
            model
            for model in OLLAMA_CATALOG
            if needle in model.name.lower() or needle in model.description.lower()
        )
