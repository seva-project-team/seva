import { useParams, Link } from "react-router-dom";
import { api } from "../api";
import { useT } from "../i18n";
import { Action, Badge, State, useApi } from "../components/ui";
import { useMe } from "../App";

/** Opening an NGO invitation link (REQ-IDN-003). It links only to the account that verified the invited contact. */
export function Join({ standalone = false }: { standalone?: boolean }) {
  const { token } = useParams();
  const { t } = useT();
  const { refresh } = useMe();
  const inv = useApi<any>(`/api/invitations/${token}`);
  const d = inv.data;
  const body = (
    <>
      <h1>{t("Invitation")}</h1>
      <State loading={inv.loading} error={inv.error}>
        {d && (
          <div className="card stack" data-testid="invitation">
            <h2>{d.agency}</h2>
            <p>{t("invited")} <strong>{d.hint}</strong> {t("to join as")} {d.roles.map((r: string) => t(`role.${r}`)).join(", ")}.</p>
            <div><Badge status={d.status} label={t(`invite.${d.status}`)} /></div>
            {d.status === "pending" && !d.signed_in && (
              <p>{t("Sign in with that phone number or email, then open this link again.")} <Link to="/">{t("Sign in")}</Link></p>
            )}
            {d.status === "pending" && d.signed_in && !d.can_accept && (
              <p className="notice warn" role="status">{t("This invitation is for a phone number or email your account has not verified. Sign in with a one-time code to that number (or verify that email), then open the link again.")}</p>
            )}
            {d.can_accept && (
              <div><Action onRun={async () => { await api.post(`/api/invitations/${token}/accept`); await refresh(); inv.reload(); }}>{t("Accept invitation")}</Action></div>
            )}
          </div>
        )}
      </State>
    </>
  );
  return standalone ? <main className="main narrow stack" id="main">{body}</main> : <div className="stack">{body}</div>;
}
