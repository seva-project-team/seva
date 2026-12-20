"""Row-level security and the restricted scheduling/discovery functions (frozen with revision 0001).

How to read this file
---------------------
PostgreSQL row-level security (RLS) adds an invisible WHERE clause to every
query made by the application role `seva_app`. Each transaction says who it
acts for with two settings:

    app.agency_id  – the NGO workspace (empty in personal mode)
    app.user_id    – the signed-in person

`app.bypass_rls = on` is used only by the background worker's claim queries
and by the broker; it is never set while serving a tenant's API request.

SECURITY DEFINER functions run with the table owner's rights (which bypass
RLS), so they are the *only* doors into data that crosses workspaces, and
each one returns the minimum needed:

    sched_claim / sched_release – book or free a person's time (no agency info stored)
    sched_is_free              – broker-only yes/no check, never the reason
    my_calendar                – the caller's own commitments across all NGOs
    discover_shifts            – published shifts the caller may see, allowlisted fields only
"""

APP = "seva_app"

AGENCY = "(current_setting('app.bypass_rls', true) = 'on' OR agency_id::text = current_setting('app.agency_id', true))"
PERSONAL = "(current_setting('app.bypass_rls', true) = 'on' OR user_id::text = current_setting('app.user_id', true))"
DUAL = ("(current_setting('app.bypass_rls', true) = 'on' OR agency_id::text = current_setting('app.agency_id', true)"
        " OR user_id::text = current_setting('app.user_id', true))")
MIXED = ("(current_setting('app.bypass_rls', true) = 'on'"
         " OR (agency_id IS NOT NULL AND agency_id::text = current_setting('app.agency_id', true))"
         " OR (agency_id IS NULL AND user_id IS NOT NULL AND user_id::text = current_setting('app.user_id', true)))")
BYPASS_ONLY = "(current_setting('app.bypass_rls', true) = 'on')"

FUNCTIONS = r"""
CREATE OR REPLACE FUNCTION sched_claim(p_user uuid, p_start timestamptz, p_end timestamptz, p_commitment uuid)
RETURNS boolean LANGUAGE plpgsql SECURITY DEFINER SET search_path = public AS $$
BEGIN
  IF current_setting('app.user_id', true) IS DISTINCT FROM p_user::text THEN
    RAISE EXCEPTION 'only the volunteer can commit their own time';
  END IF;
  INSERT INTO schedule_blocks (id, user_id, starts_at, ends_at, commitment_id, created_at)
  VALUES (gen_random_uuid(), p_user, p_start, p_end, p_commitment, now());
  RETURN true;
EXCEPTION WHEN exclusion_violation THEN
  RETURN false;
END $$;

CREATE OR REPLACE FUNCTION sched_release(p_commitment uuid)
RETURNS void LANGUAGE plpgsql SECURITY DEFINER SET search_path = public AS $$
BEGIN
  DELETE FROM schedule_blocks b
   WHERE b.commitment_id = p_commitment
     AND (b.user_id::text = current_setting('app.user_id', true)
          OR EXISTS (SELECT 1 FROM commitments c WHERE c.id = p_commitment
                     AND c.agency_id::text = current_setting('app.agency_id', true)));
END $$;

CREATE OR REPLACE FUNCTION sched_is_free(p_user uuid, p_start timestamptz, p_end timestamptz)
RETURNS boolean LANGUAGE plpgsql SECURITY DEFINER SET search_path = public AS $$
BEGIN
  IF current_setting('app.bypass_rls', true) IS DISTINCT FROM 'on'
     AND current_setting('app.user_id', true) IS DISTINCT FROM p_user::text THEN
    RAISE EXCEPTION 'calendar checks are only available to the broker or the volunteer';
  END IF;
  RETURN NOT EXISTS (SELECT 1 FROM schedule_blocks
                      WHERE user_id = p_user
                        AND tstzrange(starts_at, ends_at, '[)') && tstzrange(p_start, p_end, '[)'));
END $$;

CREATE OR REPLACE FUNCTION my_calendar()
RETURNS TABLE (commitment_id uuid, agency_id uuid, agency_name text, opportunity_title text, shift_id uuid,
               starts_at timestamptz, ends_at timestamptz, mode text, venue text, status text)
LANGUAGE sql SECURITY DEFINER SET search_path = public STABLE AS $$
  SELECT c.id, a.id, a.name, o.title, s.id, s.starts_at, s.ends_at, o.mode,
         CASE WHEN c.status = 'confirmed' THEN coalesce(nullif(o.venue_private, ''), o.area) ELSE o.area END,
         c.status
    FROM commitments c
    JOIN shifts s ON s.id = c.shift_id
    JOIN opportunities o ON o.id = s.opportunity_id
    JOIN agencies a ON a.id = c.agency_id
   WHERE c.user_id::text = current_setting('app.user_id', true)
   ORDER BY s.starts_at
$$;

CREATE OR REPLACE FUNCTION discover_shifts()
RETURNS TABLE (shift_id uuid, opportunity_id uuid, agency_id uuid, agency_name text, agency_verification text,
               title text, description text, cause text, skills text[], languages text[], mode text, area text,
               visibility text, starts_at timestamptz, ends_at timestamptz, capacity int, remaining int,
               shift_status text)
LANGUAGE sql SECURITY DEFINER SET search_path = public STABLE AS $$
  SELECT s.id, o.id, a.id, a.name, a.verification, o.title, o.description, o.cause, o.skills::text[],
         o.languages::text[], o.mode, o.area, o.visibility, s.starts_at, s.ends_at, s.capacity,
         greatest(0, s.capacity - (SELECT count(*) FROM commitments c WHERE c.shift_id = s.id
                                     AND c.status = 'confirmed'))::int,
         s.status
    FROM shifts s
    JOIN opportunities o ON o.id = s.opportunity_id
    JOIN agencies a ON a.id = o.agency_id
   WHERE a.state = 'active'
     AND (
       (o.status IN ('published', 'full') AND (
          o.visibility = 'public'
          OR (o.visibility = 'members' AND EXISTS (
                SELECT 1 FROM memberships m WHERE m.agency_id = a.id AND m.status = 'active'
                   AND m.user_id::text = current_setting('app.user_id', true)))))
       OR EXISTS (SELECT 1 FROM applications ap WHERE ap.shift_id = s.id
                   AND ap.user_id::text = current_setting('app.user_id', true))
     )
   ORDER BY s.starts_at
$$;
"""


def apply_security(op) -> None:
    from app.models import AGENCY_TABLES, DUAL_TABLES, MIXED_SCOPE_TABLES, PERSONAL_TABLES

    op.execute(
        "ALTER TABLE schedule_blocks ADD CONSTRAINT no_overlapping_commitments "
        "EXCLUDE USING gist (user_id WITH =, tstzrange(starts_at, ends_at, '[)') WITH &&)"
    )
    op.execute("ALTER TABLE schedule_blocks ADD CONSTRAINT block_positive CHECK (ends_at > starts_at)")
    op.execute("ALTER TABLE shifts ADD CONSTRAINT shift_positive CHECK (ends_at > starts_at AND capacity >= 0)")

    op.execute(f"GRANT USAGE ON SCHEMA public TO {APP}")
    op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO {APP}")
    op.execute(f"GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO {APP}")
    op.execute(f"REVOKE ALL ON schedule_blocks FROM {APP}")
    op.execute(f"REVOKE UPDATE, DELETE ON audit_events FROM {APP}")

    groups = [(AGENCY_TABLES, AGENCY), (PERSONAL_TABLES, PERSONAL), (DUAL_TABLES, DUAL),
              (MIXED_SCOPE_TABLES, MIXED), (["schedule_blocks"], BYPASS_ONLY)]
    for tables, expr in groups:
        for t in tables:
            op.execute(f"ALTER TABLE {t} ENABLE ROW LEVEL SECURITY")
            op.execute(f"CREATE POLICY scope_isolation ON {t} USING {expr} WITH CHECK {expr}")
    # AI accounts: approved platform profiles are visible to everyone (secrets are encrypted and never returned);
    # agency accounts to their agency; personal accounts to their owner. Only the platform creates platform rows.
    see = ("(current_setting('app.bypass_rls', true) = 'on' OR scope = 'platform'"
           " OR (scope = 'agency' AND agency_id::text = current_setting('app.agency_id', true))"
           " OR (scope = 'personal' AND user_id::text = current_setting('app.user_id', true)))")
    write = ("(current_setting('app.bypass_rls', true) = 'on'"
             " OR (scope = 'agency' AND agency_id::text = current_setting('app.agency_id', true))"
             " OR (scope = 'personal' AND user_id::text = current_setting('app.user_id', true)))")
    op.execute("ALTER TABLE ai_accounts ENABLE ROW LEVEL SECURITY")
    op.execute(f"CREATE POLICY scope_isolation ON ai_accounts USING {see} WITH CHECK {write}")
    # broker events: only the broker (worker) reads them; a workspace may emit events in its own name only
    op.execute("ALTER TABLE broker_events ENABLE ROW LEVEL SECURITY")
    op.execute(f"CREATE POLICY broker_read ON broker_events USING {BYPASS_ONLY} WITH CHECK {BYPASS_ONLY}")
    op.execute("CREATE POLICY broker_emit ON broker_events FOR INSERT WITH CHECK ("
               "actor_scope = 'agency:' || current_setting('app.agency_id', true) "
               "OR actor_scope = 'personal:' || current_setting('app.user_id', true))")
    # users: a person sees only their own identity row (NGOs see what was shared via memberships)
    user_expr = "(current_setting('app.bypass_rls', true) = 'on' OR id::text = current_setting('app.user_id', true))"
    op.execute("ALTER TABLE users ENABLE ROW LEVEL SECURITY")
    op.execute(f"CREATE POLICY scope_isolation ON users USING {user_expr} WITH CHECK {user_expr}")
    # shifts are agency data, but a volunteer may read shifts they hold applications for (handled by functions)

    op.execute(FUNCTIONS)
    for fn in ("sched_claim(uuid, timestamptz, timestamptz, uuid)", "sched_release(uuid)",
               "sched_is_free(uuid, timestamptz, timestamptz)", "my_calendar()", "discover_shifts()"):
        op.execute(f"REVOKE ALL ON FUNCTION {fn} FROM PUBLIC")
        op.execute(f"GRANT EXECUTE ON FUNCTION {fn} TO {APP}")
    op.execute("INSERT INTO sim_clock (id, offset_seconds) VALUES (1, 0) ON CONFLICT DO NOTHING")


def drop_security(op) -> None:
    for fn in ("sched_claim(uuid, timestamptz, timestamptz, uuid)", "sched_release(uuid)",
               "sched_is_free(uuid, timestamptz, timestamptz)", "my_calendar()", "discover_shifts()"):
        op.execute(f"DROP FUNCTION IF EXISTS {fn}")
