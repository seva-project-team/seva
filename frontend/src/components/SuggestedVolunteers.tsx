// Suggested people for an open shift (REQ-MKT-003, issue #35). The broker ranks eligible people and says why;
// it never says why someone is missing, so a clash with another NGO can't leak through this list.
import { useT } from "../i18n";
import { State, useApi } from "./ui";

type Factor = { code: string; text: string; value: string; points: number };
type Match = { key: string; name: string; member: boolean; score: number; reason: string; factors: Factor[] };
type Matches = { weights_version: string; seats_open: number; matches: Match[] };

const LANG_NAMES: Record<string, string> = { kn: "Kannada", en: "English", hi: "Hindi" };

/** A factor in the reader's language: the server sends a code and the word(s) it is about. */
export function factorText(f: Factor, t: (k: string, v?: Record<string, string>) => string): string {
  const words = (v: string) => v.split(", ").filter(Boolean).map((w) => t(LANG_NAMES[w] ?? w)).join(", ");
  switch (f.code) {
    case "skills": return f.value ? t("has {skills}", { skills: words(f.value) }) : t("general help");
    case "member": return f.points > 0 ? t("volunteers with you already") : t("marketplace volunteer who opted in to discovery");
    case "cause": return t("cares about {cause}", { cause: words(f.value) });
    case "language": return t("speaks {languages}", { languages: words(f.value) });
    case "nearby": return t("lives in {area}", { area: f.value });
    case "fairness": return f.text === "not asked recently" ? t("not asked recently") : t("asked recently");
    default: return f.text;
  }
}

export function SuggestedVolunteers({ shiftId }: { shiftId: string }) {
  const { t } = useT();
  const { data, error, loading } = useApi<Matches>(`/api/agency/shifts/${shiftId}/matches`);
  return (
    <section className="stack" aria-labelledby="suggested-h" data-testid="suggested-volunteers">
      <h2 id="suggested-h">{t("Suggested volunteers")}</h2>
      <p className="small muted">{t("Ranked by fit: skills, your own volunteers first, cause, language, distance and who was asked least recently. People who can't come are simply not listed; Seva never says why.")}</p>
      <State loading={loading} error={error} empty={(data?.matches.length ?? 0) === 0} emptyText="Nobody else fits this shift right now.">
        <ol className="matches">
          {data?.matches.map((m, i) => {
            const shown = m.factors.filter((f) => f.points > 0);
            return (
              <li key={m.key} className="card">
                <div className="spread">
                  <div><span className="match-rank" aria-hidden="true">{i + 1}</span> <strong>{m.name}</strong>
                    {!m.member && <span className="small muted"> · {t("shared when they accept")}</span>}</div>
                  <span className="small" aria-label={t("Fit {n} out of 100", { n: String(Math.round(m.score * 100)) })}>
                    <span className="fit-track" aria-hidden="true"><span className="fit-bar" style={{ width: `${Math.round(m.score * 100)}%` }} /></span>
                    <span className="fit-value">{Math.round(m.score * 100)}</span>
                  </span>
                </div>
                <ul className="factor-chips">
                  {shown.map((f) => <li key={f.code}>{factorText(f, t)}</li>)}
                </ul>
              </li>
            );
          })}
        </ol>
      </State>
    </section>
  );
}
