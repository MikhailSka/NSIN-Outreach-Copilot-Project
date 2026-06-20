"""Seed the DEV database with clean, realistic, fully-analyzed demo data.

Run inside the ``api`` container against the configured ``DATABASE_URL`` (the
``outreach`` dev DB — never ``outreach_test``)::

    docker compose run --rm api python -m scripts.seed_demo

What it does, idempotently (re-running wipes and reseeds cleanly):

1. **Wipe** every business table in one ``TRUNCATE ... RESTART IDENTITY CASCADE``
   (``flags``, ``stage_events``, ``drafts``, ``research_briefs``, ``extractions``,
   ``messages``, ``conversations``, ``contacts``, ``goals``, ``profiles``). The
   ``alembic_version`` table is left untouched, so the schema/migration state stays.
2. **Seed a profile** — an active CV + an active cover letter — and **goals**.
3. **Seed seven conversations** spread across the pipeline (2 ``new`` needing a
   response, 1 ``researching``, 1 ``replied``, 1 ``in_conversation``, 1 ``interview``,
   1 ``closed``+``won``), each FULLY populated: contact, conversation, verbatim
   inbound message(s) + outbound replies on the further-along ones, a structured
   extraction, a research brief, a current tailored draft, advisory flags, and the
   stage_events consistent with the stage. Timestamps are spread over the last ~3
   weeks so volume/“this month” charts have data.

Why insert ORM rows directly (not via the repositories): a seed wants the real
columns with no business-rule side effects (no re-analysis, no needs_response
recompute, no LLM). The model layer already defines every column and JSONB shape,
so direct inserts are the simplest faithful path. JSONB columns are written in the
exact shapes the read adapters expect — notably ``research_briefs.sources`` as
``[{"title", "url"}]`` and ``extractions.confidence`` as a per-field 0–1 map.

The funnel metric (FR-13) counts DISTINCT conversations that EVER reached each
stage from the append-only ``stage_events`` history — so each conversation gets a
stage_event for every stage it passed through (``new`` → … → current), which makes
the dashboard funnel render real drop-off.
"""

import asyncio
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from shared.db.engine import get_engine, get_sessionmaker
from shared.db.enums import (
    Channel,
    ConversationOutcome,
    ConversationStage,
    ConversationStatus,
    Direction,
    EmploymentType,
    FlagSeverity,
    FlagType,
    FlagVerdict,
    MessageSource,
    OutreachIntent,
    ProfileDocType,
    ProfileFormat,
    RemoteMode,
    Seniority,
)
from shared.db.models.ai_artifacts import Draft, Extraction, Flag, ResearchBrief
from shared.db.models.history import StageEvent
from shared.db.models.pipeline import Contact, Conversation, Message
from shared.db.models.profile_and_goals import Goal, Profile

# Business tables wiped before reseeding, in FK-safe (child → parent) order. A single
# TRUNCATE ... CASCADE would suffice, but the explicit ordered list documents the
# dependency graph and keeps the intent obvious. alembic_version is intentionally
# absent — the schema must survive.
_BUSINESS_TABLES: tuple[str, ...] = (
    "flags",
    "stage_events",
    "drafts",
    "research_briefs",
    "extractions",
    "messages",
    "conversations",
    "contacts",
    "goals",
    "profiles",
)

# All demo timestamps are anchored to a fixed "now" so a single run is internally
# consistent; offsets below are days-ago from this anchor.
_NOW = datetime.now(UTC)


def _ago(days: float) -> datetime:
    """A timezone-aware timestamp ``days`` before the anchor ``now``."""
    return _NOW - timedelta(days=days)


# --- Grounding documents (FR-01) -------------------------------------------

_CV_TEXT = (
    "Mikhail Skarakhodau — Business Solutions Architect (Warsaw, Poland). "
    "Eight years bridging business and engineering: I design and ship integrations "
    "between SAP Business One ERP, e-commerce storefronts, marketplaces and "
    "logistics carriers for a pan-European retailer, owning the integration "
    "platform end to end (SAP B1if middleware, REST/SOAP, EDI, idempotent message "
    "queues, monitoring and alerting). Strong Python and FastAPI for service and "
    "automation work, plus SQL (PostgreSQL, HANA), Docker, and CI/CD. Comfortable "
    "across the cloud stack — Azure-certified at the AZ-305 (Solutions Architect "
    "Expert) level, with hands-on AWS exposure — and I translate ambiguous "
    "stakeholder needs into clear architecture: domain decomposition, ADRs, "
    "API contracts, and pragmatic trade-offs documented for the team. I work "
    "fluently in English and Polish (Russian native) and enjoy the solution-"
    "architect blend of customer conversations, system design, and getting real "
    "systems into production."
)

_COVER_LETTER_TEXT = (
    "I'm a Business Solutions Architect who likes being the person who turns a "
    "vague requirement into a working, well-documented system. Most of my recent "
    "work is integration architecture around SAP Business One — connecting ERP, "
    "storefronts and carriers reliably — backed by Python/FastAPI services and a "
    "cloud foundation (Azure AZ-305, AWS). I value remote-friendly teams, room to "
    "grow toward a pure cloud-architecture track, and honest conversations about "
    "scope and trade-offs. If you're hiring for a Solution or Cloud Architect role "
    "where business context matters as much as the diagram, I'd be glad to talk."
)


# --- Conversation specs ----------------------------------------------------
#
# Each dict is a self-contained, fully-analyzed opportunity. ``stage_path`` lists
# every stage the conversation passed through (oldest first); a stage_event is
# emitted for each so the FR-13 funnel counts historical transitions correctly.

_CONVERSATIONS: tuple[dict, ...] = (
    # 1) NEW — strong on-target Solution Architect role via an agency. Needs a reply.
    {
        "key": "datadog",
        "days_ago": 1.2,
        "contact": {
            "name": "Sophie Laurent",
            "recruiter_company": "Talent Foundry",
            "email": "sophie.laurent@talentfoundry.io",
            "linkedin_url": "https://www.linkedin.com/in/sophie-laurent-talent",
        },
        "channel": Channel.linkedin,
        "status": ConversationStatus.open,
        "stage_path": [ConversationStage.new],
        "needs_response": True,
        "hiring_company": "Datadog",
        "role_title": "Solutions Architect",
        "next_action": "Reply with interest + ask about remote split",
        "inbound": [
            (
                1.2,
                "Hi Mikhail, I'm Sophie from Talent Foundry — we're partnering with "
                "Datadog on their EMEA pre-sales build-out. They're hiring a "
                "Solutions Architect to work alongside account teams: scoping "
                "observability deployments, running POCs, and being the technical "
                "voice in the room with enterprise customers. Your integration + "
                "cloud background looks like a strong match. The team is "
                "remote-first across the EU with occasional travel. Would you be "
                "open to a quick intro call this week?",
            ),
        ],
        "outbound": [],
        "extraction": {
            "hiring_company": "Datadog",
            "recruiter_company": "Talent Foundry",
            "is_via_agency": True,
            "role_title": "Solutions Architect",
            "recruiter_name": "Sophie Laurent",
            "seniority": Seniority.senior,
            "employment_type": EmploymentType.perm,
            "location": "EMEA (remote-first)",
            "remote": RemoteMode.remote,
            "compensation": None,
            "tech_stack": ["Observability", "Cloud (AWS/Azure/GCP)", "APIs", "Pre-sales POCs"],
            "key_points": [
                "Pre-sales Solutions Architect alongside enterprise account teams",
                "Scope observability deployments and run POCs",
                "Remote-first across the EU, occasional travel",
            ],
            "summary": (
                "Datadog (via Talent Foundry) — remote-first EMEA Solutions Architect "
                "in pre-sales: scope deployments, run POCs, be the technical voice "
                "with enterprise customers."
            ),
            "intent": OutreachIntent.new_role,
            "confidence": {
                "hiring_company": 0.97,
                "role_title": 0.95,
                "remote": 0.9,
                "seniority": 0.7,
                "compensation": 0.2,
            },
        },
        "brief": {
            "researched_company": "Datadog",
            "company_summary": (
                "Datadog is a US-headquartered observability and security platform "
                "(monitoring, logs, APM, security) used by engineering teams to watch "
                "cloud-scale systems. Publicly traded (NASDAQ: DDOG) with a large, "
                "growing EMEA go-to-market organization."
            ),
            "company_size": "5,000+ employees",
            "news": [
                "Expanded its EMEA presence with new go-to-market hires across the region.",
                "Continues to broaden the platform into cloud security and LLM observability.",
            ],
            "sources": [
                {"title": "Datadog — Company overview", "url": "https://www.datadoghq.com/about/"},
                {"title": "Datadog careers — EMEA", "url": "https://careers.datadoghq.com/"},
            ],
            "position_source_url": "https://careers.datadoghq.com/solutions-architect-emea",
            "position_requirements": [
                "Customer-facing technical experience (pre-sales / solutions / consulting)",
                "Comfort across at least one major cloud and modern API/integration patterns",
                "Ability to run POCs and translate technical value to business stakeholders",
            ],
            "position_responsibilities": [
                "Partner with account executives on enterprise deals",
                "Design and demonstrate observability deployments",
                "Lead proofs-of-concept and technical evaluations",
            ],
            "relevance_notes": (
                "Strong fit: pre-sales solutions work maps directly to the candidate's "
                "stakeholder-facing architecture experience; cloud certification and "
                "integration background cover the technical bar. Remote-first matches "
                "the 'remote' priority."
            ),
            "fit_flags": ["on_target", "remote_match"],
        },
        "draft": {
            "body": (
                "Hi Sophie, thanks for reaching out — Datadog's a company I respect, "
                "and a remote-first pre-sales Solutions Architect role is right in "
                "the direction I want to grow.\n\n"
                "A bit of why it lines up: I currently own an integration platform "
                "around SAP Business One — connecting ERP, storefronts and carriers — "
                "so I spend a lot of time scoping technical solutions and translating "
                "them for non-technical stakeholders. I'm Azure-certified at the "
                "AZ-305 (Solutions Architect Expert) level with hands-on AWS, and I "
                "genuinely enjoy the POC-and-conversation side of the job.\n\n"
                "I'd be glad to do an intro call this week. Could you share a little "
                "on the remote/travel split and the seniority band? Tuesday or "
                "Thursday afternoon CET both work for me.\n\nBest,\nMikhail"
            ),
            "included_points": [
                "Remote-first pre-sales SA matches growth direction",
                "SAP B1 integration platform ownership = stakeholder-facing scoping",
                "AZ-305 + hands-on AWS covers the cloud bar",
                "Asked about remote/travel split and seniority band",
            ],
        },
        "flags": [
            {
                "type": FlagType.goal_fit,
                "verdict": FlagVerdict.on_target,
                "target": "Solutions Architect",
                "message": "Matches target role 'Solution Architect' and the 'remote' priority.",
                "severity": FlagSeverity.info,
            },
        ],
    },
    # 2) NEW — Google Solution Engineer: a STRATEGIC-EXCEPTION below-target/warn case.
    {
        "key": "google",
        "days_ago": 0.4,
        "contact": {
            "name": "Daniel Okonkwo",
            "recruiter_company": "Google",
            "email": "dokonkwo@google.com",
            "linkedin_url": "https://www.linkedin.com/in/daniel-okonkwo",
        },
        "channel": Channel.email,
        "status": ConversationStatus.open,
        "stage_path": [ConversationStage.new],
        "needs_response": True,
        "hiring_company": "Google",
        "role_title": "Solution Engineer (Google Cloud)",
        "next_action": "Decide: strategic exception? Reply to learn scope",
        "inbound": [
            (
                0.4,
                "Hello Mikhail,\n\nI'm a technical recruiter at Google, hiring for "
                "Solution Engineers on the Google Cloud team in Warsaw. The role is "
                "hands-on pre-sales: you'd partner with customers on architecture, "
                "build demos, and run technical workshops. Given your integration and "
                "cloud experience I thought it could be a fit. The title is "
                "'Solution Engineer' rather than 'Architect', but the work is "
                "architecture-heavy. Would you like to learn more?\n\nBest,\nDaniel",
            ),
        ],
        "outbound": [],
        "extraction": {
            "hiring_company": "Google",
            "recruiter_company": "Google",
            "is_via_agency": False,
            "role_title": "Solution Engineer (Google Cloud)",
            "recruiter_name": "Daniel Okonkwo",
            "seniority": Seniority.senior,
            "employment_type": EmploymentType.perm,
            "location": "Warsaw, Poland",
            "remote": RemoteMode.hybrid,
            "compensation": None,
            "tech_stack": ["Google Cloud Platform", "Pre-sales", "Solution design", "Demos"],
            "key_points": [
                "Hands-on pre-sales Solution Engineer on Google Cloud",
                "Customer architecture, demos, technical workshops",
                "Title is 'Solution Engineer' not 'Architect' — but architecture-heavy",
            ],
            "summary": (
                "Google — Warsaw, hybrid Solution Engineer on Google Cloud: customer "
                "architecture, demos and workshops. Title isn't 'Architect' but the "
                "work is architecture-heavy."
            ),
            "intent": OutreachIntent.new_role,
            "confidence": {
                "hiring_company": 0.99,
                "role_title": 0.85,
                "location": 0.9,
                "remote": 0.6,
                "compensation": 0.1,
            },
        },
        "brief": {
            "researched_company": "Google",
            "company_summary": (
                "Google (Alphabet) is one of the largest technology companies in the "
                "world; Google Cloud is its enterprise cloud arm competing with AWS "
                "and Azure. The Warsaw engineering and cloud presence is sizeable and "
                "growing."
            ),
            "company_size": "100,000+ employees",
            "news": [
                "Google Cloud continues to invest heavily in EMEA enterprise and AI offerings.",
                "Warsaw remains a strategic engineering and cloud hub for the company.",
            ],
            "sources": [
                {"title": "Google Cloud — Solutions", "url": "https://cloud.google.com/solutions"},
                {"title": "Google Careers — Warsaw", "url": "https://www.google.com/about/careers/"},
            ],
            "position_source_url": "https://www.google.com/about/careers/applications/jobs/solution-engineer",
            "position_requirements": [
                "Customer-facing technical / pre-sales experience",
                "Cloud architecture knowledge (GCP preferred, other clouds transferable)",
                "Ability to build demos and lead technical workshops",
            ],
            "position_responsibilities": [
                "Partner with customers on cloud architecture",
                "Build and deliver technical demonstrations",
                "Run enablement workshops and POCs",
            ],
            "relevance_notes": (
                "Architecture-heavy and brand-defining, but the title is 'Solution "
                "Engineer', not the targeted 'Architect'. Worth considering as a "
                "strategic exception given Google's reputation and the GCP exposure, "
                "but it is technically below the stated target title."
            ),
            "fit_flags": ["below_target_title", "strategic_exception"],
        },
        "draft": {
            "body": (
                "Hi Daniel, thank you — Google Cloud is exactly the kind of "
                "environment I'd make an exception to my usual title preference for.\n\n"
                "I'm currently a Business Solutions Architect: I own an SAP Business "
                "One integration platform and do a lot of customer-facing scoping and "
                "design, and I'm Azure-certified at AZ-305 with hands-on AWS, so the "
                "GCP architecture and workshop side appeals to me. I'm being honest "
                "that I usually target 'Architect' titles, but the architecture-heavy "
                "Solution Engineer work you describe is genuinely interesting.\n\n"
                "Could you share the level, the on-site/hybrid expectation in Warsaw, "
                "and how the SE track maps to architecture roles internally? Happy to "
                "set up a call to learn more.\n\nBest,\nMikhail"
            ),
            "included_points": [
                "Open to it as a strategic exception (strong brand + GCP)",
                "SAP B1 integration platform + customer-facing design",
                "AZ-305 + AWS transferable to GCP",
                "Asked about level, Warsaw hybrid split, SE→architecture path",
            ],
        },
        "flags": [
            {
                "type": FlagType.goal_fit,
                "verdict": FlagVerdict.below_target,
                "target": "Solution Engineer (Google Cloud)",
                "message": (
                    "Title 'Solution Engineer' is below the target 'Architect' titles, "
                    "but strategic exceptions are allowed — strong brand and GCP "
                    "architecture work make it worth a conversation."
                ),
                "severity": FlagSeverity.warn,
            },
            {
                "type": FlagType.profile_gap,
                "verdict": None,
                "target": "Google Cloud Platform",
                "message": (
                    "Profile is strongest on Azure/AWS; GCP is the lighter area. Worth "
                    "naming honestly and framing the cloud knowledge as transferable."
                ),
                "severity": FlagSeverity.info,
            },
        ],
    },
    # 3) RESEARCHING — contract role; researched, deciding whether to engage.
    {
        "key": "adyen",
        "days_ago": 4.0,
        "contact": {
            "name": "Marta Nowak",
            "recruiter_company": "Nordic Recruit",
            "email": "marta.nowak@nordicrecruit.eu",
            "linkedin_url": "https://www.linkedin.com/in/marta-nowak-tech",
        },
        "channel": Channel.linkedin,
        "status": ConversationStatus.open,
        "stage_path": [ConversationStage.new, ConversationStage.researching],
        "needs_response": False,
        "hiring_company": "Adyen",
        "role_title": "Integration Architect",
        "next_action": "Finish research; weigh B2B contract vs. perm preference",
        "inbound": [
            (
                4.0,
                "Hi Mikhail! I'm working with Adyen (the payments platform) on an "
                "Integration Architect role — designing how merchants and partners "
                "connect to their APIs, owning integration standards and reviewing "
                "partner implementations. It's a 12-month B2B contract, hybrid in "
                "Amsterdam or largely remote for the right person. Rate is "
                "competitive (think senior-contractor day rate). Interested?",
            ),
        ],
        "outbound": [],
        "extraction": {
            "hiring_company": "Adyen",
            "recruiter_company": "Nordic Recruit",
            "is_via_agency": True,
            "role_title": "Integration Architect",
            "recruiter_name": "Marta Nowak",
            "seniority": Seniority.senior,
            "employment_type": EmploymentType.b2b,
            "location": "Amsterdam (hybrid) / remote",
            "remote": RemoteMode.hybrid,
            "compensation": "Senior contractor day rate (competitive)",
            "tech_stack": ["Payments APIs", "Integration standards", "REST", "Webhooks"],
            "key_points": [
                "Integration Architect for a payments platform",
                "Own integration standards; review partner implementations",
                "12-month B2B contract, hybrid Amsterdam or largely remote",
            ],
            "summary": (
                "Adyen (via Nordic Recruit) — Integration Architect, 12-month B2B "
                "contract, hybrid Amsterdam or remote: own merchant/partner API "
                "integration standards and reviews."
            ),
            "intent": OutreachIntent.new_role,
            "confidence": {
                "hiring_company": 0.95,
                "role_title": 0.92,
                "employment_type": 0.9,
                "compensation": 0.55,
                "remote": 0.75,
            },
        },
        "brief": {
            "researched_company": "Adyen",
            "company_summary": (
                "Adyen is a Dutch global payments platform (NASDAQ Amsterdam: ADYEN) "
                "providing end-to-end payment processing for large merchants. "
                "Engineering-led culture, strong API focus."
            ),
            "company_size": "4,000+ employees",
            "news": [
                "Adyen continues expanding its platform and partner ecosystem globally.",
                "Reported steady processed-volume growth in recent results.",
            ],
            "sources": [
                {"title": "Adyen — Company", "url": "https://www.adyen.com/about-us"},
                {"title": "Adyen Docs — API", "url": "https://docs.adyen.com/"},
            ],
            "position_source_url": "https://www.adyen.com/careers/integration-architect",
            "position_requirements": [
                "Deep API and integration design experience",
                "Track record owning integration standards and reviewing implementations",
                "Payments domain a plus (not mandatory)",
            ],
            "position_responsibilities": [
                "Define merchant/partner integration standards",
                "Review and advise on partner integrations",
                "Improve the integration developer experience",
            ],
            "relevance_notes": (
                "Excellent technical fit — owning integration standards is the "
                "candidate's core strength. The open question is employment type: "
                "this is a B2B contract while the stated preference leans permanent. "
                "Worth weighing the strong role against the contract format."
            ),
            "fit_flags": ["strong_technical_fit", "contract_vs_perm"],
        },
        "draft": {
            "body": (
                "Hi Marta, this one's genuinely interesting — owning integration "
                "standards and reviewing partner implementations is the core of what "
                "I do today, just in retail/ERP rather than payments.\n\n"
                "For context, I own an SAP Business One integration platform "
                "connecting ERP, storefronts and carriers, so designing API contracts "
                "and reviewing how partners connect is daily work; the payments domain "
                "would be the new part, and I'd ramp on it quickly.\n\n"
                "One honest question before we go further: the role is a 12-month B2B "
                "contract, and I've been leaning toward permanent positions. Is there "
                "any flexibility, or scope to convert later? If the remote split is "
                "generous I'd still like to explore it.\n\nBest,\nMikhail"
            ),
            "included_points": [
                "Integration standards + partner reviews = core strength",
                "SAP B1 platform ownership transfers; payments domain is the ramp",
                "Raised the B2B-contract vs. permanent-preference question honestly",
                "Open to it if remote split is generous",
            ],
        },
        "flags": [
            {
                "type": FlagType.goal_fit,
                "verdict": FlagVerdict.on_target,
                "target": "Integration Architect",
                "message": "Strong match to target 'Architect' roles and integration strengths.",
                "severity": FlagSeverity.info,
            },
            {
                "type": FlagType.ambiguous,
                "verdict": None,
                "target": "employment_type",
                "message": (
                    "12-month B2B contract vs. a stated lean toward permanent roles — "
                    "clarify flexibility before investing time."
                ),
                "severity": FlagSeverity.warn,
            },
        ],
    },
    # 4) REPLIED — replied, awaiting their response; no longer needs action.
    {
        "key": "spotify",
        "days_ago": 7.0,
        "contact": {
            "name": "Erik Lindqvist",
            "recruiter_company": "Spotify",
            "email": "erik.lindqvist@spotify.com",
            "linkedin_url": "https://www.linkedin.com/in/erik-lindqvist-ta",
        },
        "channel": Channel.linkedin,
        "status": ConversationStatus.open,
        "stage_path": [ConversationStage.new, ConversationStage.replied],
        "needs_response": False,
        "hiring_company": "Spotify",
        "role_title": "Cloud Solutions Architect",
        "next_action": "Await recruiter's reply on next steps",
        "inbound": [
            (
                7.5,
                "Hi Mikhail, Erik here from Spotify's talent team. We're growing a "
                "Cloud Solutions Architect group that works with internal product "
                "teams on platform and cloud design (mostly GCP, some multi-cloud). "
                "Your profile came up via your integration/cloud background. It's a "
                "permanent role, hybrid in Stockholm or remote within EU time zones. "
                "Open to a chat?",
            ),
        ],
        "outbound": [
            (
                7.0,
                "Hi Erik, thanks for reaching out — a Cloud Solutions Architect role "
                "at Spotify is right in the direction I'm targeting, and remote-within-"
                "EU works well for me from Warsaw. I'm Azure-certified at AZ-305 with "
                "hands-on AWS and currently own an SAP B1 integration platform, so the "
                "platform/cloud design side is familiar; GCP would be the area I'd ramp "
                "on. I'd be happy to set up a call — what does your week look like?",
            ),
        ],
        "extraction": {
            "hiring_company": "Spotify",
            "recruiter_company": "Spotify",
            "is_via_agency": False,
            "role_title": "Cloud Solutions Architect",
            "recruiter_name": "Erik Lindqvist",
            "seniority": Seniority.senior,
            "employment_type": EmploymentType.perm,
            "location": "Stockholm (hybrid) / remote EU",
            "remote": RemoteMode.remote,
            "compensation": None,
            "tech_stack": ["GCP", "Multi-cloud", "Platform design", "Cloud architecture"],
            "key_points": [
                "Cloud Solutions Architect working with internal product teams",
                "Mostly GCP with some multi-cloud",
                "Permanent; hybrid Stockholm or remote within EU time zones",
            ],
            "summary": (
                "Spotify — permanent Cloud Solutions Architect (hybrid Stockholm / "
                "remote EU): platform & cloud design with internal product teams, "
                "mostly GCP."
            ),
            "intent": OutreachIntent.new_role,
            "confidence": {
                "hiring_company": 0.98,
                "role_title": 0.94,
                "remote": 0.85,
                "seniority": 0.7,
                "compensation": 0.15,
            },
        },
        "brief": {
            "researched_company": "Spotify",
            "company_summary": (
                "Spotify is the Swedish audio-streaming leader (NYSE: SPOT), known for "
                "a strong engineering culture and its 'Spotify model' of autonomous "
                "squads. Heavy cloud user."
            ),
            "company_size": "9,000+ employees",
            "news": [
                "Continues investing in platform engineering and internal developer experience.",
                "Expanded podcast and audiobook offerings in multiple markets.",
            ],
            "sources": [
                {"title": "Spotify — About", "url": "https://www.spotify.com/about-us/"},
                {"title": "Spotify Engineering", "url": "https://engineering.atspotify.com/"},
            ],
            "position_source_url": "https://www.lifeatspotify.com/jobs/cloud-solutions-architect",
            "position_requirements": [
                "Cloud architecture experience across one or more major clouds",
                "Experience partnering with product/platform engineering teams",
                "Strong communication and design documentation",
            ],
            "position_responsibilities": [
                "Design cloud and platform solutions with internal teams",
                "Set architectural direction and review designs",
                "Improve internal developer experience",
            ],
            "relevance_notes": (
                "On-target: a permanent Cloud Solutions Architect role matching the "
                "target title and the remote priority. GCP-leaning where the profile "
                "is Azure/AWS-strong — transferable, worth being candid about."
            ),
            "fit_flags": ["on_target", "remote_match", "gcp_ramp"],
        },
        "draft": {
            "body": (
                "Hi Erik, following up — I'm still very interested in the Cloud "
                "Solutions Architect role and wanted to make the fit concrete.\n\n"
                "Today I own an SAP Business One integration platform (ERP, "
                "storefronts, carriers) and spend most of my time on system and API "
                "design with stakeholders, which is the heart of a solutions-architect "
                "role. I'm AZ-305 (Azure Solutions Architect Expert) certified with "
                "hands-on AWS; GCP would be my ramp, and I'm comfortable being "
                "explicit about that.\n\n"
                "Remote-within-EU from Warsaw suits me well. Whenever you've lined up "
                "next steps, I'm flexible on timing — just let me know.\n\n"
                "Best,\nMikhail"
            ),
            "included_points": [
                "Reaffirmed interest; permanent + remote-EU matches goals",
                "SAP B1 platform ownership = solutions-architect core",
                "AZ-305 + AWS; GCP named honestly as the ramp",
                "Flexible on next-step timing",
            ],
        },
        "flags": [
            {
                "type": FlagType.goal_fit,
                "verdict": FlagVerdict.on_target,
                "target": "Cloud Solutions Architect",
                "message": "Matches target 'Cloud Architect' and the 'remote' priority.",
                "severity": FlagSeverity.info,
            },
        ],
    },
    # 5) IN_CONVERSATION — back-and-forth underway with a real client (direct, not agency).
    {
        "key": "ing",
        "days_ago": 11.0,
        "contact": {
            "name": "Hanna Visser",
            "recruiter_company": "ING",
            "email": "hanna.visser@ing.com",
            "linkedin_url": "https://www.linkedin.com/in/hanna-visser-ing",
        },
        "channel": Channel.email,
        "status": ConversationStatus.open,
        "stage_path": [
            ConversationStage.new,
            ConversationStage.replied,
            ConversationStage.in_conversation,
        ],
        "needs_response": True,
        "hiring_company": "ING",
        "role_title": "Solution Architect — Integration",
        "next_action": "Send availability for the 45-min technical chat",
        "inbound": [
            (
                11.0,
                "Dear Mikhail,\n\nI'm a recruiter at ING. We're hiring a Solution "
                "Architect in our integration domain — designing how core banking, "
                "partner and customer-facing systems talk to each other, with a focus "
                "on API standards, event-driven patterns and governance. Permanent, "
                "hybrid (a few days in Amsterdam or our Warsaw hub). Your background "
                "looks relevant — would you be open to exploring it?\n\nKind regards,\n"
                "Hanna",
            ),
            (
                9.5,
                "Thanks for the quick reply, Mikhail — that's exactly the kind of "
                "experience we're after. The hiring manager would like a 45-minute "
                "technical conversation to go through a couple of integration "
                "scenarios. Could you share some availability over the next week? "
                "Warsaw hub is absolutely fine for the hybrid days.",
            ),
        ],
        "outbound": [
            (
                10.0,
                "Hi Hanna, thank you — yes, I'd be glad to explore this. Integration "
                "architecture with API standards and event-driven patterns is what I "
                "do day to day (currently around SAP Business One, connecting ERP, "
                "storefronts and carriers), and governance is part of that. The Warsaw "
                "hub for hybrid days is ideal. What would the next step look like?",
            ),
        ],
        "extraction": {
            "hiring_company": "ING",
            "recruiter_company": "ING",
            "is_via_agency": False,
            "role_title": "Solution Architect — Integration",
            "recruiter_name": "Hanna Visser",
            "seniority": Seniority.senior,
            "employment_type": EmploymentType.perm,
            "location": "Amsterdam / Warsaw hub (hybrid)",
            "remote": RemoteMode.hybrid,
            "compensation": None,
            "tech_stack": [
                "API standards",
                "Event-driven architecture",
                "Integration governance",
                "Core banking systems",
            ],
            "key_points": [
                "Solution Architect in the integration domain at a bank",
                "API standards, event-driven patterns, governance",
                "Permanent; hybrid Amsterdam or Warsaw hub",
                "Hiring manager wants a 45-min technical conversation",
            ],
            "summary": (
                "ING — permanent Solution Architect (integration domain), hybrid "
                "Amsterdam/Warsaw: API standards, event-driven patterns and governance "
                "across banking systems. Technical chat being scheduled."
            ),
            "intent": OutreachIntent.screening,
            "confidence": {
                "hiring_company": 0.98,
                "role_title": 0.9,
                "remote": 0.8,
                "location": 0.85,
                "compensation": 0.1,
            },
        },
        "brief": {
            "researched_company": "ING",
            "company_summary": (
                "ING is a Dutch multinational bank (Euronext: INGA) with a large "
                "technology organization and a strong engineering presence in Poland "
                "(including a significant Warsaw hub). Known for early adoption of "
                "agile-at-scale in banking."
            ),
            "company_size": "60,000+ employees",
            "news": [
                "ING continues to modernize its core platforms and integration landscape.",
                "Maintains a major tech hub in Poland with ongoing engineering hiring.",
            ],
            "sources": [
                {"title": "ING — About us", "url": "https://www.ing.com/About-us.htm"},
                {"title": "ING Tech Poland", "url": "https://www.ingtechpoland.com/"},
            ],
            "position_source_url": "https://www.ing.jobs/solution-architect-integration",
            "position_requirements": [
                "Solution/integration architecture experience",
                "API standards and event-driven design",
                "Comfort with governance and cross-team alignment",
            ],
            "position_responsibilities": [
                "Design integration between core, partner and customer systems",
                "Define and enforce API and event standards",
                "Guide teams and review architectural decisions",
            ],
            "relevance_notes": (
                "Very strong, on-target fit and a convenient Warsaw hub. The candidate's "
                "integration-platform ownership, API-contract and governance experience "
                "map almost one-to-one; banking is the new domain but the architecture "
                "patterns are the same."
            ),
            "fit_flags": ["on_target", "location_match", "new_domain_banking"],
        },
        "draft": {
            "body": (
                "Hi Hanna, happy to set up the technical conversation — and the Warsaw "
                "hub for hybrid days is perfect.\n\n"
                "For the integration scenarios: I'm comfortable walking through API "
                "standardization, event-driven patterns (and where they're the wrong "
                "choice), idempotency and error handling, and how I keep governance "
                "lightweight enough that teams actually follow it. Today I own an SAP "
                "Business One integration platform connecting ERP, storefronts and "
                "carriers, so I can ground the discussion in real trade-offs.\n\n"
                "For next week I'm free Tuesday and Wednesday afternoon and Friday "
                "morning CET — send whatever suits the hiring manager and I'll "
                "confirm.\n\nBest,\nMikhail"
            ),
            "included_points": [
                "Confirmed the 45-min technical chat; Warsaw hub ideal",
                "Flagged scenario topics: API standards, event-driven, idempotency, governance",
                "Grounded in real SAP B1 integration-platform ownership",
                "Offered concrete availability windows",
            ],
        },
        "flags": [
            {
                "type": FlagType.goal_fit,
                "verdict": FlagVerdict.on_target,
                "target": "Solution Architect — Integration",
                "message": "On-target 'Solution Architect' role with a convenient Warsaw hub.",
                "severity": FlagSeverity.info,
            },
        ],
    },
    # 6) INTERVIEW — reached the interview stage; still active.
    {
        "key": "zalando",
        "days_ago": 16.0,
        "contact": {
            "name": "Lukas Brandt",
            "recruiter_company": "Zalando",
            "email": "lukas.brandt@zalando.de",
            "linkedin_url": "https://www.linkedin.com/in/lukas-brandt-zalando",
        },
        "channel": Channel.linkedin,
        "status": ConversationStatus.open,
        "stage_path": [
            ConversationStage.new,
            ConversationStage.replied,
            ConversationStage.in_conversation,
            ConversationStage.interview,
        ],
        "needs_response": False,
        "hiring_company": "Zalando",
        "role_title": "Solution Architect — Commerce Platform",
        "next_action": "Prepare for system-design interview (commerce/integration)",
        "inbound": [
            (
                16.0,
                "Hi Mikhail, I'm Lukas from Zalando's recruiting team. We have a "
                "Solution Architect opening on our commerce platform — designing how "
                "catalog, checkout, fulfilment and partner systems integrate at scale. "
                "Permanent, hybrid in Berlin with strong remote flexibility. Your "
                "retail-integration background stood out. Interested in a first call?",
            ),
            (
                12.0,
                "Great speaking with you, Mikhail — the team enjoyed the conversation. "
                "We'd like to move you to the next round: a system-design interview "
                "focused on a commerce-integration scenario, plus a shorter chat on "
                "ways of working. I'll send a couple of slots shortly.",
            ),
        ],
        "outbound": [
            (
                14.5,
                "Hi Lukas, thanks — yes, I'd love a first call. Designing how catalog, "
                "checkout, fulfilment and partner systems fit together at scale is "
                "very close to my current work on an SAP B1 integration platform for "
                "an e-commerce retailer. Hybrid Berlin with remote flexibility works "
                "for me. Send some times and I'll confirm.",
            ),
        ],
        "extraction": {
            "hiring_company": "Zalando",
            "recruiter_company": "Zalando",
            "is_via_agency": False,
            "role_title": "Solution Architect — Commerce Platform",
            "recruiter_name": "Lukas Brandt",
            "seniority": Seniority.senior,
            "employment_type": EmploymentType.perm,
            "location": "Berlin (hybrid, strong remote flexibility)",
            "remote": RemoteMode.hybrid,
            "compensation": None,
            "tech_stack": [
                "Commerce platform",
                "Catalog/checkout/fulfilment integration",
                "Microservices",
                "APIs",
            ],
            "key_points": [
                "Solution Architect on a large commerce platform",
                "Integrate catalog, checkout, fulfilment, partner systems at scale",
                "Permanent; hybrid Berlin with strong remote flexibility",
                "Advanced to a system-design interview round",
            ],
            "summary": (
                "Zalando — permanent Solution Architect on the commerce platform "
                "(hybrid Berlin / remote-flexible): integrate catalog, checkout, "
                "fulfilment and partner systems at scale. In interview stage."
            ),
            "intent": OutreachIntent.screening,
            "confidence": {
                "hiring_company": 0.98,
                "role_title": 0.93,
                "remote": 0.8,
                "seniority": 0.75,
                "compensation": 0.1,
            },
        },
        "brief": {
            "researched_company": "Zalando",
            "company_summary": (
                "Zalando is Europe's largest online fashion retailer (Frankfurt: ZAL), "
                "headquartered in Berlin with a large, engineering-driven platform "
                "organization and a well-known microservices/'radical agility' culture."
            ),
            "company_size": "15,000+ employees",
            "news": [
                "Zalando continues investing in its partner/marketplace platform.",
                "Ongoing focus on logistics and fulfilment efficiency across Europe.",
            ],
            "sources": [
                {"title": "Zalando — Company", "url": "https://corporate.zalando.com/en"},
                {"title": "Zalando Engineering", "url": "https://engineering.zalando.com/"},
            ],
            "position_source_url": "https://jobs.zalando.com/solution-architect-commerce",
            "position_requirements": [
                "Solution architecture for large-scale commerce or platform systems",
                "Strong integration and API design across many services",
                "System-design depth (scaling, resilience, data flows)",
            ],
            "position_responsibilities": [
                "Architect integrations across catalog, checkout and fulfilment",
                "Partner with many teams on a shared commerce platform",
                "Drive scalability, resilience and consistency",
            ],
            "relevance_notes": (
                "Excellent, highly on-target fit: the candidate's e-commerce + ERP + "
                "carrier integration background maps directly onto a commerce platform. "
                "The upcoming system-design round will probe scaling and resilience "
                "depth — the main area to prepare."
            ),
            "fit_flags": ["on_target", "domain_match", "prep_system_design"],
        },
        "draft": {
            "body": (
                "Hi Lukas, thanks — I'm glad the conversation went well and I'm keen "
                "for the system-design round.\n\n"
                "The commerce-integration scenario sits right in my wheelhouse: I "
                "currently own an SAP Business One integration platform tying together "
                "ERP, storefronts, marketplaces and carriers, so catalog, checkout and "
                "fulfilment data flows — plus the failure modes (retries, idempotency, "
                "reconciliation) — are familiar territory. I'll come ready to reason "
                "about scaling and resilience trade-offs out loud.\n\n"
                "Both proposed slots work for me; I'll confirm as soon as the invite "
                "lands. Looking forward to it.\n\nBest,\nMikhail"
            ),
            "included_points": [
                "Confirmed enthusiasm for the system-design round",
                "Commerce-integration scenario matches SAP B1 platform work",
                "Named failure modes: retries, idempotency, reconciliation",
                "Accepted the proposed interview slots",
            ],
        },
        "flags": [
            {
                "type": FlagType.goal_fit,
                "verdict": FlagVerdict.on_target,
                "target": "Solution Architect — Commerce Platform",
                "message": (
                    "Strongly on-target 'Solution Architect' role; domain matches "
                    "retail-integration background."
                ),
                "severity": FlagSeverity.info,
            },
            {
                "type": FlagType.profile_gap,
                "verdict": None,
                "target": "Large-scale system design",
                "message": (
                    "Interview will probe scaling/resilience depth at commerce scale — "
                    "prepare concrete examples beyond mid-size integration work."
                ),
                "severity": FlagSeverity.info,
            },
        ],
    },
    # 7) CLOSED + WON — accepted/landed; status closed, outcome won.
    {
        "key": "n26",
        "days_ago": 20.0,
        "contact": {
            "name": "Claudia Fischer",
            "recruiter_company": "Bright Talent Partners",
            "email": "claudia.fischer@brighttalent.eu",
            "linkedin_url": "https://www.linkedin.com/in/claudia-fischer-recruit",
        },
        "channel": Channel.email,
        "status": ConversationStatus.closed,
        "stage_path": [
            ConversationStage.new,
            ConversationStage.replied,
            ConversationStage.in_conversation,
            ConversationStage.interview,
            ConversationStage.offer,
            ConversationStage.closed,
        ],
        "outcome": ConversationOutcome.won,
        "needs_response": False,
        "hiring_company": "N26",
        "role_title": "Cloud Solution Architect",
        "next_action": None,
        "inbound": [
            (
                20.0,
                "Hi Mikhail,\n\nI'm Claudia with Bright Talent Partners, recruiting for "
                "N26 (the mobile bank). They're hiring a Cloud Solution Architect to "
                "shape cloud and integration architecture across their platform — "
                "permanent, fully remote within the EU. Your integration + Azure/AWS "
                "profile is a great match. Shall we talk?\n\nBest,\nClaudia",
            ),
            (
                6.0,
                "Wonderful news, Mikhail — N26 would like to extend an offer for the "
                "Cloud Solution Architect role. The team was impressed across all "
                "rounds. I'll send the formal paperwork today; congratulations!",
            ),
        ],
        "outbound": [
            (
                18.0,
                "Hi Claudia, thanks for thinking of me — a fully-remote Cloud Solution "
                "Architect role at N26 is exactly what I'm targeting. I'm AZ-305 "
                "certified with hands-on AWS and currently own an SAP B1 integration "
                "platform, so cloud + integration architecture is squarely my space. "
                "I'd be happy to talk — please send some times.",
            ),
            (
                5.5,
                "That's fantastic — thank you, Claudia! I'm delighted to accept. "
                "Please go ahead with the paperwork; I'm looking forward to joining "
                "N26 and getting started.",
            ),
        ],
        "extraction": {
            "hiring_company": "N26",
            "recruiter_company": "Bright Talent Partners",
            "is_via_agency": True,
            "role_title": "Cloud Solution Architect",
            "recruiter_name": "Claudia Fischer",
            "seniority": Seniority.senior,
            "employment_type": EmploymentType.perm,
            "location": "Remote (EU)",
            "remote": RemoteMode.remote,
            "compensation": "Competitive + equity",
            "tech_stack": [
                "Cloud architecture",
                "AWS",
                "Integration",
                "Microservices",
                "Event-driven",
            ],
            "key_points": [
                "Cloud Solution Architect at a mobile bank",
                "Shape cloud + integration architecture across the platform",
                "Permanent, fully remote within the EU",
                "Offer extended and accepted",
            ],
            "summary": (
                "N26 (via Bright Talent Partners) — permanent, fully-remote Cloud "
                "Solution Architect: shape cloud and integration architecture across "
                "the platform. Offer accepted (won)."
            ),
            "intent": OutreachIntent.new_role,
            "confidence": {
                "hiring_company": 0.96,
                "role_title": 0.95,
                "remote": 0.95,
                "employment_type": 0.9,
                "compensation": 0.5,
            },
        },
        "brief": {
            "researched_company": "N26",
            "company_summary": (
                "N26 is a German mobile bank (neobank) headquartered in Berlin, "
                "operating across the EU with a fully digital, cloud-native banking "
                "platform and a remote-friendly engineering culture."
            ),
            "company_size": "1,500+ employees",
            "news": [
                "N26 continues expanding its product range across European markets.",
                "Maintains a cloud-native platform and a strongly remote engineering setup.",
            ],
            "sources": [
                {"title": "N26 — About", "url": "https://n26.com/en-eu/about-n26"},
                {"title": "N26 Careers", "url": "https://n26.com/en-eu/careers"},
            ],
            "position_source_url": "https://n26.com/en-eu/careers/cloud-solution-architect",
            "position_requirements": [
                "Cloud architecture across a major cloud (AWS strongly relevant)",
                "Integration and event-driven design experience",
                "Comfort operating in a fully-remote, regulated environment",
            ],
            "position_responsibilities": [
                "Define cloud and integration architecture across the platform",
                "Guide teams on scalable, secure, compliant designs",
                "Drive architectural consistency in a remote organization",
            ],
            "relevance_notes": (
                "Ideal, fully on-target match: target title, fully remote (top priority), "
                "and a cloud + integration mandate that aligns precisely with the "
                "candidate's AZ-305/AWS certification and integration-platform ownership. "
                "Outcome: offer accepted."
            ),
            "fit_flags": ["on_target", "remote_match", "ideal_fit"],
        },
        "draft": {
            "body": (
                "Hi Claudia, thank you so much — I'm thrilled to accept N26's offer "
                "for the Cloud Solution Architect role.\n\n"
                "It's exactly the move I was looking for: a fully-remote, target-title "
                "architecture role where cloud and integration meet, which is where "
                "I'm strongest (AZ-305 plus hands-on AWS, and years owning an SAP B1 "
                "integration platform). Please proceed with the paperwork and let me "
                "know what you need from me to get started.\n\n"
                "Thanks again for making this such a smooth process — I'm really "
                "looking forward to it.\n\nBest,\nMikhail"
            ),
            "included_points": [
                "Formally accepted the N26 offer",
                "Confirmed it matches goals: remote + target title + cloud/integration",
                "AZ-305 + AWS + SAP B1 platform as the grounding fit",
                "Asked what's needed to get started",
            ],
        },
        "flags": [
            {
                "type": FlagType.goal_fit,
                "verdict": FlagVerdict.on_target,
                "target": "Cloud Solution Architect",
                "message": (
                    "Ideal match: target 'Cloud Architect' title and the top 'remote' "
                    "priority. Offer accepted."
                ),
                "severity": FlagSeverity.info,
            },
        ],
    },
)


async def _wipe(session: AsyncSession) -> None:
    """Truncate every business table (FK-safe via CASCADE); keep alembic_version."""
    # One TRUNCATE over all tables resets identity sequences and cascades FK refs in a
    # single statement — clean and order-independent. alembic_version is excluded so
    # the migration state (schema) survives the reseed.
    table_list = ", ".join(_BUSINESS_TABLES)
    await session.execute(text(f"TRUNCATE TABLE {table_list} RESTART IDENTITY CASCADE"))


async def _seed_profile(session: AsyncSession) -> None:
    """Insert the active CV + cover letter (FR-01) and the goals singleton."""
    session.add(
        Profile(
            filename="mikhail-skarakhodau-cv.md",
            format=ProfileFormat.md,
            doc_type=ProfileDocType.cv,
            raw_text=_CV_TEXT,
            is_active=True,
            parsed_at=_ago(21),
            created_at=_ago(21),
            updated_at=_ago(21),
        )
    )
    session.add(
        Profile(
            filename="mikhail-skarakhodau-cover-letter.md",
            format=ProfileFormat.md,
            doc_type=ProfileDocType.cover_letter,
            raw_text=_COVER_LETTER_TEXT,
            is_active=True,
            parsed_at=_ago(21),
            created_at=_ago(21),
            updated_at=_ago(21),
        )
    )
    session.add(
        Goal(
            target_roles=["Solution Architect", "Cloud Architect"],
            priorities=["remote", "growth", "comp"],
            avoid_roles=["Pure sales"],
            deal_breakers=None,
            allow_strategic_exceptions=True,
            notes=(
                "Targeting Solution/Cloud Architect roles. Remote strongly preferred; "
                "open to hybrid with a Warsaw hub. Strategic exceptions allowed for "
                "exceptional companies even if the title isn't exactly 'Architect'."
            ),
            created_at=_ago(21),
            updated_at=_ago(21),
        )
    )
    await session.flush()


async def _seed_conversation(session: AsyncSession, spec: dict) -> None:
    """Insert one fully-analyzed conversation and all its child artifacts."""
    base = spec["days_ago"]

    # Contact ---------------------------------------------------------------
    c = spec["contact"]
    contact = Contact(
        name=c["name"],
        recruiter_company=c.get("recruiter_company"),
        email=c.get("email"),
        linkedin_url=c.get("linkedin_url"),
        created_at=_ago(base),
        updated_at=_ago(base),
    )
    session.add(contact)
    await session.flush()  # assign contact.id

    # Conversation ----------------------------------------------------------
    # updated_at tracks the most recent activity; for closed/further-along ones the
    # latest message is more recent than the first inbound, so derive it from the
    # smallest days_ago across all messages.
    msg_offsets = [o for o, _ in spec.get("inbound", [])] + [
        o for o, _ in spec.get("outbound", [])
    ]
    latest_offset = min(msg_offsets) if msg_offsets else base
    conversation = Conversation(
        contact_id=contact.id,
        hiring_company=spec.get("hiring_company"),
        role_title=spec.get("role_title"),
        channel=spec["channel"],
        direction=Direction.inbound,
        status=spec["status"],
        stage=spec["stage_path"][-1],
        outcome=spec.get("outcome"),
        needs_response=spec["needs_response"],
        next_action=spec.get("next_action"),
        notes=spec.get("notes"),
        created_at=_ago(base),
        updated_at=_ago(latest_offset),
    )
    session.add(conversation)
    await session.flush()  # assign conversation.id

    # Messages (verbatim thread) -------------------------------------------
    first_message_id = None
    for offset, body in spec.get("inbound", []):
        m = Message(
            conversation_id=conversation.id,
            direction=Direction.inbound,
            channel=spec["channel"],
            body=body,
            source=MessageSource.email
            if spec["channel"] == Channel.email
            else MessageSource.paste,
            external_id=None,
            sent_at=_ago(offset),
            ingested_at=_ago(offset),
            is_recruitment=True,
            processed=True,
        )
        session.add(m)
        await session.flush()
        if first_message_id is None:
            first_message_id = m.id
    for offset, body in spec.get("outbound", []):
        session.add(
            Message(
                conversation_id=conversation.id,
                direction=Direction.outbound,
                channel=spec["channel"],
                body=body,
                source=MessageSource.manual,
                external_id=None,
                sent_at=_ago(offset),
                ingested_at=_ago(offset),
                is_recruitment=True,
                processed=True,
            )
        )

    # Stage events (one per stage in the path; from->to chained) ------------
    # Spread the transitions between the conversation's creation and the latest
    # activity so the history reads chronologically.
    path = spec["stage_path"]
    n = len(path)
    span = max(base - latest_offset, 0.0)
    prev: ConversationStage | None = None
    for i, stage in enumerate(path):
        # Evenly distribute event timestamps across [created, latest].
        frac = 0.0 if n == 1 else i / (n - 1)
        at_offset = base - span * frac
        session.add(
            StageEvent(
                conversation_id=conversation.id,
                from_stage=prev,
                to_stage=stage,
                at=_ago(at_offset),
            )
        )
        prev = stage

    # Extraction (1:1) ------------------------------------------------------
    e = spec["extraction"]
    session.add(
        Extraction(
            conversation_id=conversation.id,
            source_message_id=first_message_id,
            hiring_company=e.get("hiring_company"),
            recruiter_company=e.get("recruiter_company"),
            is_via_agency=e.get("is_via_agency", False),
            role_title=e.get("role_title"),
            recruiter_name=e.get("recruiter_name"),
            seniority=e.get("seniority"),
            employment_type=e.get("employment_type"),
            location=e.get("location"),
            remote=e.get("remote"),
            compensation=e.get("compensation"),
            tech_stack=e.get("tech_stack", []),
            key_points=e.get("key_points", []),
            job_url=e.get("job_url"),
            intent=e.get("intent"),
            summary=e["summary"],
            confidence=e.get("confidence", {}),
            edited_by_user=False,
            created_at=_ago(base),
            updated_at=_ago(base),
        )
    )

    # Research brief (1:1) --------------------------------------------------
    b = spec["brief"]
    session.add(
        ResearchBrief(
            conversation_id=conversation.id,
            researched_company=b["researched_company"],
            company_summary=b.get("company_summary"),
            company_size=b.get("company_size"),
            news=b.get("news", []),
            # Stored as [{"title","url"}] — the exact JSONB shape the read adapter expects.
            sources=b.get("sources", []),
            position_source_url=b.get("position_source_url"),
            position_requirements=b.get("position_requirements", []),
            position_responsibilities=b.get("position_responsibilities", []),
            relevance_notes=b.get("relevance_notes"),
            fit_flags=b.get("fit_flags", []),
            generated_at=_ago(base),
        )
    )

    # Current draft ---------------------------------------------------------
    d = spec["draft"]
    session.add(
        Draft(
            conversation_id=conversation.id,
            body=d["body"],
            included_points=d.get("included_points", []),
            edited_body=None,
            edited_by_user=False,
            is_current=True,
            generated_at=_ago(latest_offset),
        )
    )

    # Advisory flags --------------------------------------------------------
    for f in spec.get("flags", []):
        session.add(
            Flag(
                conversation_id=conversation.id,
                type=f["type"],
                verdict=f.get("verdict"),
                target=f["target"],
                message=f["message"],
                severity=f.get("severity", FlagSeverity.info),
                user_note=f.get("user_note"),
                dismissed=False,
                created_at=_ago(base),
            )
        )


async def _counts(session: AsyncSession) -> dict[str, int]:
    """Row counts per business table, for the run summary."""
    out: dict[str, int] = {}
    for table in _BUSINESS_TABLES:
        out[table] = await session.scalar(text(f"SELECT count(*) FROM {table}")) or 0
    return out


async def seed(specs: Sequence[dict] = _CONVERSATIONS) -> dict[str, int]:
    """Wipe and reseed the dev database; return the post-seed row counts."""
    maker = get_sessionmaker()
    async with maker() as session:
        async with session.begin():
            await _wipe(session)
            await _seed_profile(session)
            for spec in specs:
                await _seed_conversation(session, spec)
        counts = await _counts(session)
    # Dispose the engine so the script exits cleanly (no lingering pool connections).
    await get_engine().dispose()
    return counts


def _print_summary(counts: dict[str, int]) -> None:
    print("\n=== Outreach Copilot — demo data seeded ===")
    label = {
        "profiles": "Documents (CV + cover letter)",
        "goals": "Goals",
        "contacts": "Contacts",
        "conversations": "Conversations",
        "messages": "Messages",
        "extractions": "Extractions",
        "research_briefs": "Research briefs",
        "drafts": "Drafts",
        "flags": "Flags",
        "stage_events": "Stage events",
    }
    # Print in a readable, parent→child order.
    order = (
        "profiles",
        "goals",
        "contacts",
        "conversations",
        "messages",
        "extractions",
        "research_briefs",
        "drafts",
        "flags",
        "stage_events",
    )
    for key in order:
        print(f"  {label.get(key, key):<32} {counts.get(key, 0)}")
    print("===========================================\n")


def main() -> None:
    counts = asyncio.run(seed())
    _print_summary(counts)


if __name__ == "__main__":
    main()
