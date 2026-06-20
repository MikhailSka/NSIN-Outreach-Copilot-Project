"""Intake feature (FR-03): manual paste intake of a recruiter message.

This module follows the canonical hexagonal template (ADR-003): ``domain`` (pure),
``application/ports`` (Protocol contracts), ``application/use_cases`` (orchestration),
and ``adapters/inbound/http`` (the transport boundary).

Cross-feature rule (ADR-003): features never import one another. ``intake`` declares
its own outbound :class:`ConversationCreator` port; the composition root bridges it
to the tracking feature's ``CreateConversation`` use-case.
"""
