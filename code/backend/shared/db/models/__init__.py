"""Model package — importing it registers every table on ``Base.metadata``.

Alembic's ``env.py`` and the test fixtures import this package so the full schema
is visible for autogenerate / ``create_all``.
"""

from shared.db.models.action_event import ActionEvent
from shared.db.models.ai_artifacts import Draft, Extraction, Flag, ResearchBrief
from shared.db.models.app_settings import AppSettings
from shared.db.models.history import StageEvent
from shared.db.models.imported_email import ImportedEmail
from shared.db.models.pipeline import Contact, Conversation, Message
from shared.db.models.profile_and_goals import Goal, Profile

__all__ = [
    "Profile",
    "Goal",
    "Contact",
    "Conversation",
    "Message",
    "Extraction",
    "ResearchBrief",
    "Draft",
    "Flag",
    "StageEvent",
    "AppSettings",
    "ImportedEmail",
    "ActionEvent",
]
