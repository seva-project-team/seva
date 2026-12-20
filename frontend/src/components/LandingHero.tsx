import { BellRing, CalendarClock, Hand, HeartHandshake, ShieldCheck, UserPlus, Users } from "lucide-react";
import { useT } from "../i18n";

/** The front page's story (approved 2026-12-20): what the AI helpers do for an NGO, in plain words, without jargon.
 *  The activity feed is a labelled example of real agent actions, not live data. */
export function LandingHero() {
  const { t } = useT();
  const feed = [
    { icon: UserPlus, text: t("Invited 6 volunteers for Saturday maths tutoring"), when: "09:10" },
    { icon: CalendarClock, text: t("Rescheduled a clash privately: Asha moved to the 4 PM slot"), when: "09:12" },
    { icon: BellRing, text: t("Sent 12 reminders in Kannada and English"), when: "10:00" },
    { icon: Hand, text: t("Asked you before inviting 30 people outside your NGO"), when: "10:05", waiting: true },
  ];
  const steps = [
    { icon: Users, title: t("Find and invite"), text: t("Helpers match open shifts with volunteers who fit, and invite them.") },
    { icon: CalendarClock, title: t("Sort out clashes"), text: t("A clash with another NGO is caught before anyone commits, and stays private.") },
    { icon: BellRing, title: t("Remind and follow up"), text: t("Reminders go out on time, and hours are verified after the day.") },
  ];
  return (
    <section className="hero" aria-labelledby="hero-title">
      <div className="row"><span className="logo-mark" aria-hidden="true"><HeartHandshake size={20} strokeWidth={1.8} /></span><strong>{t("app.name")}</strong></div>
      <div className="stack">
        <h1 id="hero-title" className="display">{t("Your volunteer team, run by AI helpers you stay in charge of.")}</h1>
        <p>{t("Seva's helpers find and invite volunteers, sort out clashes and send reminders. You approve anything that matters.")}</p>
      </div>
      <figure className="feed" aria-labelledby="feed-title" data-testid="agent-feed">
        <figcaption id="feed-title" className="eyebrow">{t("What the helpers did this morning")} <span className="feed-tag">{t("Example")}</span></figcaption>
        <ol>
          {feed.map((f) => (
            <li key={f.text} className={f.waiting ? "waiting" : ""}>
              <f.icon size={16} strokeWidth={1.8} aria-hidden="true" />
              <span className="grow">{f.text}</span>
              {f.waiting ? <span className="feed-tag strong">{t("Waiting for you")}</span> : <time>{f.when}</time>}
            </li>
          ))}
        </ol>
      </figure>
      <div className="how" aria-labelledby="how-title" role="region">
        <h2 id="how-title" className="eyebrow">{t("How it works")}</h2>
        <ol className="steps" data-testid="how-it-works">
          {steps.map((s, i) => (
            <li key={s.title}>
              <span className="step-no" aria-hidden="true">{i + 1}</span>
              <div><strong>{s.title}</strong><p>{s.text}</p></div>
            </li>
          ))}
        </ol>
      </div>
      <p className="trust" data-testid="trust-line">
        <ShieldCheck size={18} strokeWidth={1.8} aria-hidden="true" />
        <span>{t("No helper acts without your permission, and every step is written to an audit log you can read.")}</span>
      </p>
    </section>
  );
}
