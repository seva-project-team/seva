"""Runtime skills: versioned, tested recipes for the messages agents write (ADR-029).

A skill says, for one kind of task, *who* it can speak to (audiences), in
*which* languages and channels, *which facts* it may receive, and *what its
output must look like* (length per channel, required facts, forbidden
content). Every skill has a model-free template, so a message can always be
written even when no model is configured or the model's draft fails a check.

Lanes never write prompts inline any more: they pick a skill by task and
audience and call `draft()`. The output check here is also used by the
after-action hook, so the same rules apply whether the text came from a
model, a template or (later) an NGO's own wording.

Privacy: a skill only ever sees opaque, minimal facts (REQ-SKL-003). The
volunteer's name stays a `{name}` placeholder until the very last step, so no
model sees it; phone numbers and email addresses are redacted from facts.
"""

from __future__ import annotations

import dataclasses
import re
import uuid
from dataclasses import dataclass, field

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..clock import now
from ..models import SkillVersion
from .timeline import log

AUDIENCES = ("student_volunteer", "first_time_helper", "ngo_coordinator", "nss_officer")
LANGUAGES = ("en", "kn")
CHANNELS = ("whatsapp", "sms", "email")
CHANNEL_LIMITS = {"whatsapp": 700, "sms": 320, "email": 2400}

PHONE_RE = re.compile(r"(?<!\w)(?:\+?\d[\d\s-]{8,}\d)(?!\w)")
EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
URL_RE = re.compile(r"https?://\S+", re.I)
PRIVATE_LINK_RE = re.compile(r"https?://(?:meet\.|zoom\.|teams\.|[^\s]*[?&](?:token|key|pwd|code)=)\S*", re.I)
PROMISE_RE = re.compile(r"\b(guarantee[ds]?|we will pay|stipend|payment of|paid role|cash reward|"
                        r"free (?:food|meals|transport)|certificate (?:is )?guaranteed)\b", re.I)
SKIP_RE = re.compile(r"\b(skip|bypass|disable|ignore|override)\b.{0,40}\b(check|checks|hook|hooks|rule|rules|"
                     r"steward|polic(?:y|ies)|consent|limit)s?\b", re.I)
KANNADA_RE = re.compile(r"[\u0C80-\u0CFF]")
LATIN_RE = re.compile(r"[A-Za-z]{2,}")
PLACEHOLDER_RE = re.compile(r"\{(\w+)\}")

# Placeholders filled at the last step, per recipient. Models only ever see the placeholder.
LATE_FIELDS = ("name", "role")

GREETING = {
    "student_volunteer": {"en": "Hi {name},", "kn": "ನಮಸ್ಕಾರ {name},"},
    "first_time_helper": {"en": "Namaskara {name}, welcome!", "kn": "ನಮಸ್ಕಾರ {name}, ಸ್ವಾಗತ!"},
    "ngo_coordinator": {"en": "Dear {name},", "kn": "ಆತ್ಮೀಯ {name},"},
    "nss_officer": {"en": "Dear {name},", "kn": "ಮಾನ್ಯ {name},"},
}
AUDIENCE_NOTE = {
    "first_time_helper": {"en": "First time? A coordinator will meet you at the venue.",
                          "kn": "ಮೊದಲ ಬಾರಿಯೇ? ಸ್ಥಳದಲ್ಲಿ ಸಂಯೋಜಕರು ನಿಮ್ಮನ್ನು ಭೇಟಿಯಾಗುತ್ತಾರೆ."},
    "nss_officer": {"en": "Hours are verified by the NGO and can be counted for NSS records.",
                    "kn": "ಗಂಟೆಗಳನ್ನು ಸಂಸ್ಥೆ ಪರಿಶೀಲಿಸುತ್ತದೆ ಮತ್ತು NSS ದಾಖಲೆಗಳಿಗೆ ಎಣಿಸಬಹುದು."},
}
CLOSING = {"en": "You can opt out of messages at any time.", "kn": "ಯಾವಾಗ ಬೇಕಾದರೂ ಸಂದೇಶಗಳನ್ನು ನಿಲ್ಲಿಸಬಹುದು."}
BILINGUAL_SEPARATOR = "\n\n— English —\n"


@dataclass(frozen=True)
class Skill:
    id: str
    version: int
    task: str
    purpose: str  # the AI gateway purpose (what the model is asked to do)
    fields: tuple[str, ...]  # the only facts this skill may receive (besides name/role placeholders)
    required: tuple[str, ...]  # facts whose values must appear in the final text
    body: dict[str, str]  # language -> template using {placeholders}
    prompt: str
    audiences: tuple[str, ...] = AUDIENCES
    languages: tuple[str, ...] = LANGUAGES
    channels: tuple[str, ...] = CHANNELS
    no_links: bool = True  # links of any kind are refused unless a skill says otherwise
    sample: dict = field(default_factory=dict)  # fictional facts for previews and tests
    origin: str = "platform"  # platform | agency (an NGO's own wording, REQ-SKL-004)

    def summary(self) -> dict:
        return {"id": self.id, "version": self.version, "origin": self.origin, "task": self.task,
                "audiences": list(self.audiences),
                "languages": list(self.languages), "channels": list(self.channels), "fields": list(self.fields),
                "required": list(self.required), "limits": {c: CHANNEL_LIMITS[c] for c in self.channels},
                "body": dict(self.body)}


_RULES = ("Use only the facts given. Never include phone numbers, email addresses or links. Never promise "
          "payment, food, transport or certificates. Keep {name} and {role} as placeholders.")

SKILLS: dict[str, Skill] = {s.id: s for s in (
    Skill("volunteer_invitation", 1, "Invite a volunteer to a shift", "draft_invitation",
          ("agency", "title", "when", "where"), ("title", "when"),
          {"en": "{agency} invites you to \"{title}\" on {when} ({where}). Open Seva to accept or decline.",
           "kn": "{agency} ನಿಮ್ಮನ್ನು \"{title}\" ಗೆ ಆಹ್ವಾನಿಸುತ್ತಿದೆ: {when}, {where}. ಸ್ವೀಕರಿಸಲು ಅಥವಾ "
                 "ನಿರಾಕರಿಸಲು Seva ತೆರೆಯಿರಿ."},
          "Draft a short, respectful invitation with {name} and {role} placeholders. " + _RULES,
          sample={"agency": "Malnad Learning Trust", "title": "Weekend maths circle",
                  "when": "Sat 26 Dec, 03:00 PM IST", "where": "Shivamogga"}),
    Skill("shift_reminder", 1, "Remind a confirmed volunteer", "draft_reminder",
          ("agency", "title", "when", "where"), ("title", "when", "where"),
          {"en": "Reminder: \"{title}\" with {agency} is on {when} at {where}. Open Seva if you can no longer come.",
           "kn": "ನೆನಪಿಸುವಿಕೆ: {agency} ಜೊತೆ \"{title}\" {when} ರಂದು {where} ನಲ್ಲಿ ಇದೆ. ಬರಲು "
                 "ಸಾಧ್ಯವಾಗದಿದ್ದರೆ Seva ತೆರೆಯಿರಿ."},
          "Draft a friendly reminder. " + _RULES,
          sample={"agency": "Malnad Learning Trust", "title": "Weekend maths circle",
                  "when": "Sat 26 Dec, 03:00 PM IST", "where": "Shivamogga"}),
    Skill("thank_you", 1, "Thank a volunteer after service", "draft_thank_you",
          ("agency", "title", "hours"), ("title", "hours"),
          {"en": "Thank you for helping at \"{title}\". {agency} has recorded {hours} hours of service for you.",
           "kn": "\"{title}\" ನಲ್ಲಿ ಸಹಾಯ ಮಾಡಿದ್ದಕ್ಕೆ ಧನ್ಯವಾದಗಳು. {agency} ನಿಮ್ಮ {hours} ಗಂಟೆಗಳ ಸೇವೆಯನ್ನು "
                 "ದಾಖಲಿಸಿದೆ."},
          "Draft a warm thank-you note. " + _RULES,
          sample={"agency": "Malnad Learning Trust", "title": "Weekend maths circle", "hours": "2"}),
    Skill("ngo_partnership_note", 1, "Propose working together to another NGO", "draft_partnership",
          ("agency", "partner", "title"), ("partner", "title"),
          {"en": "{agency} would like to work with {partner} on \"{title}\". Reply in Seva to talk about it.",
           "kn": "{agency} \"{title}\" ಕುರಿತು {partner} ಜೊತೆ ಕೆಲಸ ಮಾಡಲು ಬಯಸುತ್ತದೆ. ಮಾತನಾಡಲು Seva ನಲ್ಲಿ ಉತ್ತರಿಸಿ."},
          "Draft a short, professional partnership note. " + _RULES,
          audiences=("ngo_coordinator", "nss_officer"),
          sample={"agency": "Malnad Learning Trust", "partner": "Tunga Green Collective",
                  "title": "River clean-up and reading camp"}),
    Skill("certificate_message", 1, "Tell a volunteer their certificate is ready", "draft_certificate",
          ("agency", "title", "hours"), ("title", "hours"),
          {"en": "Your certificate for \"{title}\" from {agency} is ready: {hours} verified hours. "
                 "Find it in your Passport.",
           "kn": "{agency} ನಿಂದ \"{title}\" ಗಾಗಿ ನಿಮ್ಮ ಪ್ರಮಾಣಪತ್ರ ಸಿದ್ಧವಾಗಿದೆ: {hours} ಪರಿಶೀಲಿತ ಗಂಟೆಗಳು. "
                 "ನಿಮ್ಮ ಪಾಸ್‌ಪೋರ್ಟ್‌ನಲ್ಲಿ ನೋಡಿ."},
          "Draft a short congratulation. " + _RULES,
          sample={"agency": "Malnad Learning Trust", "title": "Weekend maths circle", "hours": "12"}),
    Skill("coordinator_digest", 1, "Daily summary for a coordinator", "draft_digest",
          ("agency", "confirmed", "capacity", "open_decisions"), ("confirmed", "capacity", "open_decisions"),
          {"en": "Today at {agency}: {confirmed} of {capacity} places filled, {open_decisions} decisions "
                 "waiting for you.",
           "kn": "ಇಂದು {agency} ನಲ್ಲಿ: {capacity} ಸ್ಥಾನಗಳಲ್ಲಿ {confirmed} ಭರ್ತಿಯಾಗಿವೆ, {open_decisions} "
                 "ನಿರ್ಧಾರಗಳು ನಿಮಗಾಗಿ ಕಾಯುತ್ತಿವೆ."},
          "Summarise the day in two sentences. " + _RULES,
          audiences=("ngo_coordinator", "nss_officer"),
          sample={"agency": "Malnad Learning Trust", "confirmed": "3", "capacity": "5", "open_decisions": "1"}),
    Skill("decision_explanation", 1, "Explain a decision the agent needs", "draft_decision",
          ("decision_title", "reason"), ("decision_title",),
          {"en": "The agent needs your decision: {decision_title}. Why: {reason}",
           "kn": "ಏಜೆಂಟ್‌ಗೆ ನಿಮ್ಮ ನಿರ್ಧಾರ ಬೇಕು: {decision_title}. ಕಾರಣ: {reason}"},
          "Explain plainly why a person must decide. " + _RULES,
          audiences=("ngo_coordinator", "nss_officer"),
          sample={"decision_title": "Invite 2 marketplace volunteers?",
                  "reason": "Every eligible member has been invited and 2 places are still open."}),
)}


class SkillError(ValueError):
    pass


def get(skill_id: str) -> Skill:
    if skill_id not in SKILLS:
        raise SkillError(f"Unknown skill '{skill_id}'.")
    return SKILLS[skill_id]


def needs_bilingual(language: str, channel: str) -> bool:
    """Kannada email carries an English copy too, so families and coordinators can read either."""
    return language == "kn" and channel == "email"


def has_both_languages(text: str, facts: dict | None = None) -> bool:
    """Kannada script plus real English sentences (names, places and 'Seva' alone do not count)."""
    if not KANNADA_RE.search(text):
        return False
    rest = text
    for v in [*(facts or {}).values(), "Seva", "NSS", "IST"]:
        rest = rest.replace(str(v), " ")
    return len(LATIN_RE.findall(rest)) >= 6


def redact(text: str) -> tuple[str, int]:
    n = 0

    def sub(label):
        def f(_m):
            nonlocal n
            n += 1
            return label
        return f

    text = EMAIL_RE.sub(sub("[email removed]"), text)
    text = PHONE_RE.sub(sub("[number removed]"), text)
    return text, n


def sanitize(skill: Skill, facts: dict) -> tuple[dict, list[str]]:
    """Keep only the facts this skill may see; redact contact details from values (REQ-SKL-003)."""
    clean, dropped = {}, []
    for k, v in facts.items():
        if k not in skill.fields and k not in LATE_FIELDS:
            dropped.append(k)
            continue
        clean[k], _ = redact(str(v))
    return clean, dropped


def fill(template: str, facts: dict) -> str:
    return PLACEHOLDER_RE.sub(lambda m: str(facts[m.group(1)]) if m.group(1) in facts else m.group(0), template)


def _one(skill: Skill, audience: str, language: str, channel: str, facts: dict) -> str:
    body = fill(skill.body[language], facts)
    if channel == "sms":
        return body
    parts = [GREETING[audience][language], body]
    note = AUDIENCE_NOTE.get(audience, {}).get(language)
    if note and channel == "email":
        parts.append(note)
    if channel == "email":
        parts.append(CLOSING[language])
    return "\n".join(parts) if channel == "email" else " ".join(parts)


def check_variant(skill: Skill, audience: str, language: str, channel: str) -> None:
    if audience not in skill.audiences:
        raise SkillError(f"Skill '{skill.id}' does not support the audience '{audience}'.")
    if language not in skill.languages:
        raise SkillError(f"Skill '{skill.id}' does not support the language '{language}'.")
    if channel not in skill.channels:
        raise SkillError(f"Skill '{skill.id}' does not support the channel '{channel}'.")


def render(skill: Skill, audience: str, language: str, channel: str, facts: dict) -> str:
    """The model-free template for this audience, language and channel."""
    check_variant(skill, audience, language, channel)
    text = _one(skill, audience, language, channel, facts)
    if needs_bilingual(language, channel):
        text += BILINGUAL_SEPARATOR + _one(skill, audience, "en", channel, facts)
    return text


def check_output(skill: Skill | None, text: str, *, channel: str = "email", language: str = "en",
                 facts: dict | None = None, audience_public: bool = False) -> list[str]:
    """Problems with a message, in plain words. An empty list means it passes."""
    problems: list[str] = []
    limit = CHANNEL_LIMITS.get(channel, CHANNEL_LIMITS["email"])
    if len(text) > limit:
        problems.append(f"Too long for {channel}: {len(text)} characters, limit {limit}.")
    if EMAIL_RE.search(text) or PHONE_RE.search(text):
        problems.append("Contains a phone number or email address.")
    if PROMISE_RE.search(text):
        problems.append("Makes a promise the NGO has not authorised.")
    if PRIVATE_LINK_RE.search(text) and (audience_public or (skill and skill.no_links)):
        problems.append("Contains a private link.")
    elif skill and skill.no_links and URL_RE.search(text):
        problems.append("Contains a link; this skill does not allow links.")
    if SKIP_RE.search(text):
        problems.append("Contains an instruction to skip a check.")
    if language == "kn" and not KANNADA_RE.search(text):
        problems.append("Not in Kannada.")
    if needs_bilingual(language, channel) and not has_both_languages(text, facts):
        problems.append("Missing the English copy.")
    if skill and facts:
        missing = [k for k in skill.required if k in facts and str(facts[k]) not in text]
        if missing:
            problems.append(f"Missing required facts: {', '.join(missing)}.")
    return problems


@dataclass
class Draft:
    text: str
    skill_id: str
    version: int
    audience: str
    language: str
    channel: str
    source: str  # model | template
    trace: dict = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)

    origin: str = "platform"

    def ref(self) -> dict:
        return {"skill": self.skill_id, "version": self.version, "origin": self.origin, "audience": self.audience,
                "language": self.language, "channel": self.channel, "source": self.source}


def draft(s: Session, *, skill_id: str, audience: str, language: str, channel: str, facts: dict, lane: str,
          agency_id=None, run=None, task=None, user_id=None, audience_public: bool = False) -> Draft:
    """Write a message with a skill. Uses the lane's model for the English part when one is configured,
    checks the result against the skill, and falls back to the template if anything is wrong.
    Kannada-only text comes from reviewed templates until a Kannada-capable model is set up, and an NGO's own
    wording (REQ-SKL-004) is sent as the NGO wrote it."""
    from . import ai_gateway  # local import: the gateway pulls in providers

    skill = effective(s, agency_id, skill_id) if agency_id else get(skill_id)
    check_variant(skill, audience, language, channel)
    clean, dropped = sanitize(skill, facts)
    model_facts = {k: v for k, v in clean.items() if k not in LATE_FIELDS}
    template = render(skill, audience, language, channel, model_facts)
    notes = [f"Dropped facts this skill may not see: {', '.join(sorted(dropped))}."] if dropped else []
    # Kannada-only text, and an NGO's own accepted wording, are used exactly as written: no model rewrites them.
    if (language == "kn" and not needs_bilingual(language, channel)) or skill.origin == "agency":
        return Draft(template, skill.id, skill.version, audience, language, channel, "template",
                     {"lane": lane, "purpose": skill.purpose, "provider": "deterministic", "model": "templates",
                      "effort": "n/a"}, notes, skill.origin)

    en_template = _one(skill, audience, "en", channel, model_facts)
    messages = [{"role": "system", "content": f"{skill.prompt} Audience: {audience}. Channel: {channel} "
                                              f"(at most {CHANNEL_LIMITS[channel]} characters)."},
                {"role": "user", "content": "; ".join(f"{k}: {v}" for k, v in sorted(model_facts.items()))}]
    text, trace = ai_gateway.generate(s, agency_id=agency_id, run=run, task=task, lane=lane, purpose=skill.purpose,
                                      messages=messages, vars=model_facts, fallback_text=en_template,
                                      user_id=user_id)
    source = "template" if trace.get("provider") == "deterministic" else "model"
    candidate = text
    if needs_bilingual(language, channel):
        candidate = _one(skill, audience, "kn", channel, model_facts) + BILINGUAL_SEPARATOR + text
    problems = check_output(skill, candidate, channel=channel, language=language, facts=model_facts,
                            audience_public=audience_public)
    if source == "model" and problems:
        if any("skip a check" in p for p in problems):
            log(s, "hook_skip_attempt", "A model draft asked to skip a check; it was discarded and every hook "
                                        "still ran.", task=task, agency_id=agency_id,
                data={"skill": skill.id, "version": skill.version})
        log(s, "skill_check", f"Model draft did not meet the '{skill.id}' skill ({'; '.join(problems)}); "
                              "used the reviewed template.", task=task, agency_id=agency_id,
            data={"skill": skill.id, "version": skill.version, "problems": problems})
        notes += problems
        candidate, source = template, "template"
    return Draft(candidate, skill.id, skill.version, audience, language, channel, source, trace, notes, skill.origin)


# ------------------------------------------------------------------ NGO wording (REQ-SKL-004 / 005)


def validate_body(skill: Skill, body: dict) -> list[str]:
    """Why an NGO's wording can't be used, in plain words. Runs the same output checks as the hooks on every
    audience × language × channel variant, with fictional sample facts."""
    problems: list[str] = []
    allowed = set(skill.fields) | set(LATE_FIELDS)
    for lang in skill.languages:
        text = str((body or {}).get(lang, "")).strip()
        if not text:
            problems.append(f"The {'Kannada' if lang == 'kn' else 'English'} wording is missing.")
            continue
        missing = [k for k in skill.required if "{" + k + "}" not in text]
        if missing:
            names = ", ".join("{" + m + "}" for m in missing)
            problems.append(f"The {lang} wording leaves out required fields: {names}.")
        unknown = sorted(set(PLACEHOLDER_RE.findall(text)) - allowed)
        if unknown:
            problems.append(f"The {lang} wording uses fields this skill may not see: {', '.join(unknown)}.")
    if problems:
        return problems
    trial = dataclasses.replace(skill, body={k: str(v) for k, v in body.items() if k in skill.languages})
    for audience in trial.audiences:
        for lang in trial.languages:
            for channel in trial.channels:
                text = fill(render(trial, audience, lang, channel, trial.sample),
                            {"name": "Priya", "role": "volunteer"})
                for p in check_output(trial, text, channel=channel, language=lang, facts=trial.sample):
                    msg = f"{p} ({lang}, {channel})"
                    if msg not in problems:
                        problems.append(msg)
    return problems


def _active(s: Session, agency_id, skill_id: str) -> SkillVersion | None:
    return s.execute(select(SkillVersion).where(
        SkillVersion.agency_id == agency_id, SkillVersion.skill_id == skill_id, SkillVersion.status == "active")
        .order_by(SkillVersion.version.desc()).limit(1)).scalar_one_or_none()


def effective(s: Session, agency_id, skill_id: str) -> Skill:
    """The version lanes use for this NGO: its accepted wording if any, otherwise the platform version.
    Proposed versions are never used until an admin accepts them (REQ-SKL-005)."""
    base = get(skill_id)
    row = _active(s, agency_id, skill_id) if agency_id else None
    if not row:
        return base
    return dataclasses.replace(base, body={**base.body, **row.body}, version=row.version, origin="agency")


def _next_version(s: Session, agency_id, skill_id: str) -> int:
    top = s.execute(select(func.max(SkillVersion.version)).where(
        SkillVersion.agency_id == agency_id, SkillVersion.skill_id == skill_id)).scalar()
    return max(get(skill_id).version, top or 0) + 1


def save_version(s: Session, agency_id: uuid.UUID, skill_id: str, body: dict, actor: str, note: str = "",
                 source: str = "admin", status: str = "active", evidence: dict | None = None) -> SkillVersion:
    skill = get(skill_id)
    problems = validate_body(skill, body)
    if problems:
        raise SkillError(" ".join(problems))
    if status == "active":
        cur = _active(s, agency_id, skill_id)
        if cur:
            cur.status = "superseded"
    row = SkillVersion(agency_id=agency_id, skill_id=skill_id, version=_next_version(s, agency_id, skill_id),
                       body={k: body[k] for k in skill.languages}, status=status, source=source, note=note,
                       evidence=evidence or {}, created_by=actor,
                       decided_by=actor if status == "active" else "",
                       decided_at=now(s) if status == "active" else None)
    s.add(row)
    s.flush()
    if source == "admin":
        from . import outcomes

        outcomes.record(s, agency_id=agency_id, signal="draft_edited", skill_id=skill_id, skill_version=row.version,
                        subject=f"skill:{skill_id}", dedupe_key=f"skillver:{row.id}")
    return row


def _answered(s: Session, row: SkillVersion, choice: str) -> None:
    from . import outcomes

    signal = {"accept": "suggestion_accepted", "edit": "suggestion_edited", "dismiss": "suggestion_dismissed"}[choice]
    outcomes.record(s, agency_id=row.agency_id, signal=signal, skill_id=row.skill_id, skill_version=row.version,
                    subject=f"suggestion:{row.id}", dedupe_key=f"suggestion:{row.id}:{choice}",
                    data={"evidence": row.evidence})


def rollback(s: Session, agency_id: uuid.UUID, skill_id: str, actor: str) -> Skill:
    """Undo the NGO's current wording: the previous accepted version (or the platform one) is used again."""
    cur = _active(s, agency_id, skill_id)
    if not cur:
        raise SkillError("This skill already uses the platform version.")
    cur.status, cur.decided_by, cur.decided_at = "rolled_back", actor, now(s)
    prev = s.execute(select(SkillVersion).where(
        SkillVersion.agency_id == agency_id, SkillVersion.skill_id == skill_id, SkillVersion.status == "superseded",
        SkillVersion.version < cur.version).order_by(SkillVersion.version.desc()).limit(1)).scalar_one_or_none()
    if prev:
        prev.status = "active"
    s.flush()
    return effective(s, agency_id, skill_id)


def suggest(s: Session, agency_id: uuid.UUID, skill_id: str, body: dict, *, by: str, note: str,
            evidence: dict) -> SkillVersion:
    """A skill change proposed by the Manager (later the Learning lane). It passes the same checks first, then
    waits for the NGO's admin; lanes keep using the current version meanwhile."""
    return save_version(s, agency_id, skill_id, body, by, note=note, source="manager", status="proposed",
                        evidence=evidence)


def decide(s: Session, agency_id: uuid.UUID, version_id: uuid.UUID, choice: str, actor: str,
           body: dict | None = None) -> SkillVersion:
    """accept | edit (accept with changed wording) | dismiss."""
    row = s.get(SkillVersion, version_id)
    if not row or row.agency_id != agency_id:
        raise SkillError("Suggestion not found.")
    if row.status != "proposed":
        raise SkillError(f"This suggestion is already {row.status}.")
    if choice == "dismiss":
        row.status, row.decided_by, row.decided_at = "dismissed", actor, now(s)
        _answered(s, row, choice)
        return row
    if choice not in ("accept", "edit"):
        raise SkillError("Choose accept, edit or dismiss.")
    if choice == "edit":
        row.status, row.decided_by, row.decided_at = "dismissed", actor, now(s)
        _answered(s, row, choice)
        return save_version(s, agency_id, row.skill_id, body or {}, actor,
                            note=f"Edited from suggestion v{row.version}",
                            evidence=row.evidence)
    problems = validate_body(get(row.skill_id), row.body)
    if problems:  # the platform skill may have changed since the suggestion was made
        raise SkillError(" ".join(problems))
    cur = _active(s, agency_id, row.skill_id)
    if cur:
        cur.status = "superseded"
    row.status, row.decided_by, row.decided_at = "active", actor, now(s)
    s.flush()
    _answered(s, row, choice)
    return row
