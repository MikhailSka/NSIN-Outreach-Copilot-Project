"""Python mirrors of every PostgreSQL enum in the data architecture (DBML).

Each class is a :class:`enum.StrEnum` whose member values are the EXACT label
strings from the DBML. ``shared.db.models._types.pg_enum`` builds the SQLAlchemy
``Enum`` type from these, storing ``.value`` (not ``.name``) via a
``values_callable`` so the DB labels match the DBML verbatim.
"""

import enum


class Channel(enum.StrEnum):
    email = "email"
    linkedin = "linkedin"
    other = "other"


class Direction(enum.StrEnum):
    # v1 uses inbound; outbound reserved for v2.
    inbound = "inbound"
    outbound = "outbound"


class ConversationStatus(enum.StrEnum):
    open = "open"
    snoozed = "snoozed"
    closed = "closed"


class ConversationStage(enum.StrEnum):
    new = "new"
    researching = "researching"
    replied = "replied"
    in_conversation = "in_conversation"
    interview = "interview"
    offer = "offer"
    closed = "closed"


class ConversationOutcome(enum.StrEnum):
    won = "won"
    lost = "lost"


class MessageSource(enum.StrEnum):
    email = "email"
    paste = "paste"
    import_ = "import"  # 'import' is a Python keyword; value stays "import".
    manual = "manual"


class ImportStatus(enum.StrEnum):
    # Stage of a row in the Gmail history-import staging table (FR-02 / ADR-014).
    pending = "pending"  # loaded raw, not yet triaged
    relevant = "relevant"  # triaged: passes the FR-04 relevance gate
    not_relevant = "not_relevant"  # triaged: filtered out
    analyzed = "analyzed"  # relevant + deep pipeline run, promoted to a conversation


class MessageCategory(enum.StrEnum):
    recruitment = "recruitment"
    # Job-THEMED automation that is NOT genuine outreach (FR-04 item 6): a job-alert /
    # talent-community digest subscription, and a feedback / satisfaction survey.
    job_alert = "job_alert"
    survey = "survey"
    invoice = "invoice"
    marketplace = "marketplace"
    newsletter = "newsletter"
    sales = "sales"
    personal = "personal"
    other = "other"


class Seniority(enum.StrEnum):
    junior = "junior"
    mid = "mid"
    senior = "senior"
    lead = "lead"
    exec = "exec"


class EmploymentType(enum.StrEnum):
    perm = "perm"
    contract = "contract"
    b2b = "b2b"
    other = "other"


class RemoteMode(enum.StrEnum):
    onsite = "onsite"
    hybrid = "hybrid"
    remote = "remote"


class OutreachIntent(enum.StrEnum):
    new_role = "new_role"
    follow_up = "follow_up"
    screening = "screening"
    other = "other"


class DraftTone(enum.StrEnum):
    warm_professional = "warm_professional"
    formal = "formal"
    casual = "casual"


class FlagType(enum.StrEnum):
    goal_fit = "goal_fit"
    profile_gap = "profile_gap"
    low_confidence = "low_confidence"
    ambiguous = "ambiguous"


class FlagVerdict(enum.StrEnum):
    on_target = "on_target"
    below_target = "below_target"
    off_target = "off_target"


class FlagSeverity(enum.StrEnum):
    info = "info"
    warn = "warn"


class ProfileFormat(enum.StrEnum):
    pdf = "pdf"
    docx = "docx"
    md = "md"


class ProfileDocType(enum.StrEnum):
    # The kind of uploaded grounding document (RW-3). Multiple documents may be
    # active at once; all active ones feed the AI grounding.
    cv = "cv"
    cover_letter = "cover_letter"
    other = "other"


class ActionEventType(enum.StrEnum):
    """The value-bearing actions logged in ``action_event`` (FR-13 / ADR-016).

    A **superset** of the canonical AI-action catalog: the five AI ids (``filter`` /
    ``extract`` / ``research`` / ``draft`` / ``ai_edit`` — see ``shared.llm.actions``,
    ADR-015) PLUS the non-AI value events analytics also credits (``import`` /
    ``message_added`` / ``note_added``). Analytics weights each row by its
    ``baseline[action_type].(manual − assisted)`` and sums over the rows in range, so
    time-saved tracks **work done**, not raw conversation volume.

    The AI members MUST keep the same values as ``LLMAction`` (a shared test asserts
    this) — ADR-015 owns the AI actions, this enum owns the analytics superset. Ids are
    stable persistence keys (rename = data migration); display labels are a UI concern.
    """

    # --- AI actions (must mirror ``shared.llm.actions.LLMAction``, ADR-015) -------
    filter = "filter"  # FR-04 relevance gate, incl. the import triage pass
    extract = "extract"  # FR-05 structured extraction
    research = "research"  # FR-06 company + position research brief
    draft = "draft"  # FR-07 tailored reply draft
    ai_edit = "ai_edit"  # FR-19 instruction-driven conversation edit
    # --- Non-AI value events (analytics-only; outside ADR-015) --------------------
    import_ = "import"  # a message brought into the tracker (Gmail import / live sync)
    message_added = "message_added"  # a message manually pasted / appended (FR-03/FR-09)
    note_added = "note_added"  # a note saved on a conversation
