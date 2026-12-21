import { useEffect, useRef, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { Copy, Download, Share2 } from "lucide-react";
import { hm, IST, range } from "../api";
import { useT } from "../i18n";
import { useMe } from "../App";
import { Badge, State, useApi } from "./ui";

/** Social share cards (REQ-INS-004). Three cards, each built only from what is already public or what the sharer
 * owns: a public activity, a volunteer's card for one of their share links (REQ-PAS-006, ADR-031), and an NGO's
 * month in numbers (fewer than 10 volunteers is never counted exactly, REQ-INS-003).
 * Sharing uses the phone's own share sheet (Web Share) when there is one; otherwise copy the link or save the
 * picture. Seva never posts anywhere by itself. */

export type CardContent = {
  heading: string; // small line on top: the NGO, or "Volunteer milestone"
  title: string;
  stat?: { value: string; label: string };
  lines: string[];
  url?: string; // absolute
  text: string; // what goes with the link in a chat message
};

export type PublicCard = {
  id: string; title: string; organization: string; verification: string; cause: string; description: string;
  skills: string[]; languages: string[]; mode: string; area: string; url: string;
  next: { starts_at: string; ends_at: string; places_left: number }[];
  cohosts?: string[]; // partner NGOs co-hosting it (REQ-NGO-009)
};

export type ImpactCard = {
  organization: string; month: string; hours: number; activities: number;
  volunteers: { count: number | null; fewer_than: number | null };
};

const SIZE = 1080;

function wrap(ctx: CanvasRenderingContext2D, text: string, width: number): string[] {
  const out: string[] = [];
  let line = "";
  for (const word of text.split(/\s+/)) {
    const next = line ? `${line} ${word}` : word;
    if (ctx.measureText(next).width > width && line) {
      out.push(line);
      line = word;
    } else line = next;
  }
  if (line) out.push(line);
  return out;
}

/** Draws the card as a square picture (fits WhatsApp, Instagram and status posts). False when there's no canvas. */
export function drawCard(canvas: HTMLCanvasElement, c: CardContent, footer: string): boolean {
  const ctx = canvas.getContext?.("2d");
  if (!ctx) return false;
  canvas.width = SIZE;
  canvas.height = SIZE;
  const css = getComputedStyle(document.documentElement);
  const tok = (name: string) => css.getPropertyValue(name).trim() || "black"; // design tokens, read at draw time
  const font = (w: number, px: number) => `${w} ${px}px Inter, "Noto Sans Kannada", system-ui, sans-serif`;
  ctx.fillStyle = tok("--brand-800");
  ctx.fillRect(0, 0, SIZE, SIZE);
  ctx.fillStyle = tok("--brand-50");
  ctx.fillRect(60, 60, SIZE - 120, SIZE - 120);
  const x = 120;
  const width = SIZE - 240;
  let y = 170;
  ctx.fillStyle = tok("--brand-600");
  ctx.font = font(600, 36);
  ctx.fillText(c.heading, x, y, width);
  y += 90;
  ctx.fillStyle = tok("--brand-900");
  ctx.font = font(700, 68);
  for (const l of wrap(ctx, c.title, width).slice(0, 3)) {
    ctx.fillText(l, x, y, width);
    y += 84;
  }
  if (c.stat) {
    y += 40;
    ctx.fillStyle = tok("--brand-700");
    ctx.font = font(700, 150);
    ctx.fillText(c.stat.value, x, y + 100, width);
    y += 160;
    ctx.font = font(500, 40);
    ctx.fillText(c.stat.label, x, y, width);
    y += 40;
  }
  y += 50;
  ctx.fillStyle = tok("--brand-900");
  ctx.font = font(400, 38);
  for (const l of c.lines.flatMap((line) => wrap(ctx, line, width)).slice(0, 6)) {
    if (y > SIZE - 200) break;
    ctx.fillText(l, x, y, width);
    y += 54;
  }
  ctx.fillStyle = tok("--brand-600");
  ctx.font = font(600, 32);
  ctx.fillText(footer, x, SIZE - 120, width);
  return true;
}

/** Preview of a card plus Share, Copy link and Save picture. */
export function ShareCard({ content, fileName, testId = "share-card" }: { content: CardContent; fileName: string; testId?: string }) {
  const { t } = useT();
  const canvas = useRef<HTMLCanvasElement>(null);
  const [drawn, setDrawn] = useState(false);
  const [done, setDone] = useState("");
  const footer = t("Seva · volunteering made simple");
  useEffect(() => {
    const draw = () => canvas.current && setDrawn(drawCard(canvas.current, content, footer));
    draw();
    document.fonts?.ready.then(draw).catch(() => {});
  }, [content, footer]);
  const blob = () => new Promise<Blob | null>((res) => (canvas.current && drawn ? canvas.current.toBlob(res, "image/png") : res(null)));
  const share = async () => {
    const b = await blob();
    const file = b ? new File([b], `${fileName}.png`, { type: "image/png" }) : null;
    const data: ShareData = { title: content.title, text: content.text, url: content.url };
    try {
      if (file && navigator.canShare?.({ files: [file] })) await navigator.share({ ...data, files: [file] });
      else if (navigator.share) await navigator.share(data);
      else return copy();
      setDone(t("Shared."));
    } catch (e) {
      if ((e as Error)?.name !== "AbortError") setDone(t("Couldn't open sharing on this device. Copy the link instead."));
    }
  };
  const copy = async () => {
    const msg = [content.text, content.url].filter(Boolean).join(" ");
    try {
      await navigator.clipboard.writeText(msg);
      setDone(t("Copied. Paste it into any chat or post."));
    } catch {
      setDone(t("Couldn't copy here. Select the text and copy it."));
    }
  };
  const save = async () => {
    const b = await blob();
    if (!b) return;
    const a = document.createElement("a");
    a.href = URL.createObjectURL(b);
    a.download = `${fileName}.png`;
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  };
  return (
    <div className="stack share-card" data-testid={testId}>
      <figure className="share-preview" aria-label={t("Card preview")}>
        <div className="small share-heading">{content.heading}</div>
        <div className="share-title">{content.title}</div>
        {content.stat && <div><div className="kpi">{content.stat.value}</div><div className="small">{content.stat.label}</div></div>}
        {content.lines.map((l) => <div className="small" key={l}>{l}</div>)}
        <figcaption className="small muted">{footer}</figcaption>
      </figure>
      <canvas ref={canvas} hidden aria-hidden="true" />
      <p className="small muted">{content.text}{content.url ? ` ${content.url}` : ""}</p>
      <div className="row">
        <button type="button" onClick={share}><Share2 size={16} aria-hidden="true" /> {t("Share")}</button>
        {content.url && <button type="button" className="secondary" onClick={copy}><Copy size={16} aria-hidden="true" /> {t("Copy link")}</button>}
        {drawn && <button type="button" className="secondary" onClick={save}><Download size={16} aria-hidden="true" /> {t("Save picture")}</button>}
      </div>
      {done && <p className="small" role="status">{done}</p>}
    </div>
  );
}

const when = (iso: string, lang: string) => new Date(iso).toLocaleDateString(lang === "kn" ? "kn-IN" : "en-IN",
  { weekday: "short", day: "numeric", month: "short", timeZone: IST });

export function opportunityContent(c: PublicCard, t: (k: string, v?: Record<string, string>) => string, lang: string): CardContent {
  const n = c.next[0];
  const lines = [c.mode === "remote" ? t("Online") : c.area,
    n ? t("Next: {when}, {n} places left", { when: when(n.starts_at, lang), n: String(n.places_left) }) : t("No upcoming dates yet"),
    c.cause].filter(Boolean);
  return { heading: c.organization, title: c.title, lines, url: `${window.location.origin}${c.url}`,
    text: t("Volunteer with {org}: {title}", { org: c.organization, title: c.title }) };
}

/** A Share button for a public activity: opens its public card, exactly as anyone with the link would see it. */
export function OpportunityShare({ id }: { id: string }) {
  const { t, lang } = useT();
  const [open, setOpen] = useState(false);
  const card = useApi<PublicCard>(open ? `/api/public/opportunities/${id}` : null);
  return (
    <>
      <button type="button" className="secondary sm" aria-expanded={open} onClick={() => setOpen(!open)} data-testid="share-activity">
        <Share2 size={14} aria-hidden="true" /> {t("Share")}
      </button>
      {open && (
        <State loading={card.loading} error={card.error}>
          {card.data && <ShareCard content={opportunityContent(card.data, t, lang)} fileName={`seva-${card.data.title}`} testId="activity-card" />}
        </State>
      )}
    </>
  );
}

/** The page a shared activity link opens (/o/:id). Works signed in or out; shows public fields only. */
export function PublicOpportunity({ standalone = false }: { standalone?: boolean }) {
  const { id } = useParams();
  const { t, lang } = useT();
  const { me } = useMe();
  const { data, error, loading } = useApi<PublicCard>(`/api/public/opportunities/${id}`);
  const body = (
    <State loading={loading} error={error}>
      {data && (
        <article className="card stack" data-testid="public-activity">
          <div className="small">{data.organization} {data.verification !== "none" && <Badge status="verified" label={t("Verified organization")} />}</div>
          <h1>{data.title}</h1>
          {(data.cohosts ?? []).length > 0 && <div className="small" data-testid="cohosts">{t("Together with {names}", { names: data.cohosts!.join(", ") })}</div>}
          <p>{data.description}</p>
          <div className="small">{data.mode === "remote" ? t("Online") : data.area} · {data.cause}</div>
          {data.skills.length > 0 && <div className="small muted">{t("Skills")}: {data.skills.join(", ")}</div>}
          <h2>{t("Upcoming dates")}</h2>
          {data.next.length === 0 ? <p className="muted">{t("No upcoming dates yet")}</p> : (
            <ul className="stack">
              {data.next.map((n) => <li key={n.starts_at}>{range(n.starts_at, n.ends_at)} · {t("{n} places left", { n: String(n.places_left) })}</li>)}
            </ul>
          )}
          <p className="small muted">{t("The exact place is shared with confirmed volunteers only.")}</p>
          <div className="row">
            {me?.workspace === "personal" ? <Link className="btn" to={`/discover?q=${encodeURIComponent(data.title)}`}>{t("Find it in Discover")}</Link>
              : !me ? <><Link className="btn" to="/signup">{t("Create an account to apply")}</Link> <Link to="/">{t("Sign in")}</Link></> : null}
          </div>
          <ShareCard content={opportunityContent(data, t, lang)} fileName={`seva-${data.title}`} />
        </article>
      )}
    </State>
  );
  return standalone ? <main className="main narrow stack" id="main">{body}</main> : <div className="stack">{body}</div>;
}

type Rec = { organization: string; title: string; date: string; minutes: number; status: string };

/** What a volunteer's share card shows: exactly the share link's rule (domain/sharing.shared_view), computed here
 * from their own Passport so making a card doesn't count as someone opening the link. */
export function linkCardContent(name: string, records: Rec[], organizations: string[], url: string,
  t: (k: string, v?: Record<string, string>) => string, lang: string): CardContent {
  const rows = records.filter((r) => r.status === "verified" && (organizations.length === 0 || organizations.includes(r.organization)))
    .sort((a, b) => b.date.localeCompare(a.date));
  const minutes = rows.reduce((n, r) => n + r.minutes, 0);
  const orgs = [...new Set(rows.map((r) => r.organization))].sort();
  const latest = rows[0];
  return {
    heading: t("Verified volunteering"), title: name,
    stat: { value: hm(minutes), label: t("verified by {orgs}", { orgs: orgs.join(", ") }) },
    lines: latest ? [t("Latest: {title}, {date}", { title: latest.title, date: when(latest.date, lang) })] : [],
    url, text: t("I've volunteered {hours} with Seva. Here are my verified hours:", { hours: hm(minutes) }),
  };
}

/** The share card for a share link the volunteer just made (REQ-PAS-006, ADR-031). Its link is that share link,
 * so switching the link off also stops the card's link. */
export function ShareLinkCard({ url, organizations }: { url: string; organizations: string[] }) {
  const { t, lang } = useT();
  const { me } = useMe();
  const [open, setOpen] = useState(false);
  const passport = useApi<{ records: Rec[] }>(open ? "/api/me/passport" : null);
  return (
    <div className="stack" data-testid="link-share">
      <div><button type="button" className="secondary sm" aria-expanded={open} onClick={() => setOpen(!open)}>
        <Share2 size={14} aria-hidden="true" /> {open ? t("Hide") : t("Make a share card")}
      </button></div>
      {open && (
        <State loading={passport.loading} error={passport.error}>
          {passport.data && (
            <>
              <p className="small muted">{t("The card shows only what this link shows: your name, the organizations, hours and latest activity. Never your phone, email or address.")}</p>
              <ShareCard content={linkCardContent(me?.user.name ?? "", passport.data.records, organizations, url, t, lang)}
                fileName="seva-volunteering" testId="milestone-card" />
            </>
          )}
        </State>
      )}
    </div>
  );
}

function months(n: number): string[] {
  const now = new Date();
  return Array.from({ length: n }, (_, i) => {
    const d = new Date(now.getFullYear(), now.getMonth() - i, 1);
    return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}`;
  });
}

/** An NGO's month in numbers, for its own social posts. */
export function ImpactShare() {
  const { t, lang } = useT();
  const [month, setMonth] = useState(months(1)[0]);
  const { data, error, loading } = useApi<ImpactCard>(`/api/agency/share-card?month=${month}`);
  const label = (m: string) => new Date(`${m}-01T00:00:00`).toLocaleDateString(lang === "kn" ? "kn-IN" : "en-IN", { month: "long", year: "numeric" });
  const people = (v: ImpactCard["volunteers"]) => v.count === null
    ? t("Fewer than {n} volunteers", { n: String(v.fewer_than) }) : t("{n} volunteers", { n: String(v.count) });
  return (
    <section className="card stack" data-testid="impact-share">
      <h2><Share2 size={18} aria-hidden="true" /> {t("Share this month's impact")}</h2>
      <p className="small muted">{t("Only verified hours count. Fewer than 10 volunteers is never shown as an exact number, so nobody can be singled out.")}</p>
      <label className="small">{t("Month")}{" "}
        <select value={month} onChange={(e) => setMonth(e.target.value)}>
          {months(6).map((m) => <option key={m} value={m}>{label(m)}</option>)}
        </select>
      </label>
      <State loading={loading} error={error}>
        {data && (data.hours === 0 ? <p className="muted">{t("No verified hours in this month yet.")}</p> : (
          <ShareCard fileName={`seva-impact-${month}`} testId="impact-card" content={{
            heading: data.organization, title: label(data.month),
            stat: { value: String(data.hours), label: t("verified volunteer hours") },
            lines: [data.activities === 1 ? t("1 activity") : t("{n} activities", { n: String(data.activities) }), people(data.volunteers)],
            url: window.location.origin,
            text: t("{org} in {month}: {hours} hours of volunteering.", { org: data.organization, month: label(data.month), hours: String(data.hours) }),
          }} />
        ))}
      </State>
    </section>
  );
}
