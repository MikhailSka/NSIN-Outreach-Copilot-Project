"""Per-action prompt-override application (FR-14).

FR-14 lets the operator override an AI action's prompt template in Settings. The
hard requirement is that an override **can't drop the actual content** the action
operates on (the recruiter message, the pasted context, the grounding) — otherwise a
careless override would silently break extraction/drafting/etc.

So overrides use a **documented placeholder convention**: an override template may
embed named tokens like ``{message}`` / ``{context}`` where the runtime content should
go. :func:`apply_prompt_override` substitutes the supplied tokens; **any token the
template omits is appended** under a labelled block, so the content is always present
whether or not the author remembered the placeholder.

Substitution is a **plain, literal** replacement of the exact ``{name}`` tokens we
supply — it deliberately does NOT use ``str.format`` / ``string.Formatter``, so an
override containing arbitrary braces (a JSON example like ``{"k": 1}``, or even a lone
``{``) is passed through verbatim and can never raise. Tokens we don't supply are left
untouched.

When no override is configured the action uses its built-in default prompt — this
helper is only invoked on the override path.
"""

from __future__ import annotations


def apply_prompt_override(template: str, content: dict[str, str]) -> str:
    """Render an override ``template`` with named ``content`` blocks (FR-14).

    ``content`` maps a token name (e.g. ``"message"``, ``"context"``) to the runtime
    text. For each token:

    - if ``template`` contains the literal ``{token}``, every occurrence is replaced
      with the content there;
    - otherwise the block is **appended** to the end under an upper-cased label, so
      omitting the placeholder can never drop the content.

    Any other braces in the template (JSON examples, stray ``{``) are preserved
    verbatim — substitution is literal, never a format-string parse. The result is the
    final prompt string sent to the provider.
    """
    rendered = template
    appended: list[str] = []
    for name, value in content.items():
        token = "{" + name + "}"
        if token in rendered:
            rendered = rendered.replace(token, value)
        else:
            # The template forgot this token → append it so the content survives.
            appended.append(f'{name.upper()}:\n"""\n{value}\n"""')

    if not appended:
        return rendered
    return rendered.rstrip() + "\n\n" + "\n\n".join(appended) + "\n"
