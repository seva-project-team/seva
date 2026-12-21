# Seva

Seva helps NGOs organise volunteers. It is a student project (VTU, Shivamogga).

- **One volunteer, one account, many NGOs.** A volunteer signs up once and can help several NGOs, with one
  personal calendar across all of them.
- **Each NGO is private.** An NGO sees only its own people and shifts, never what a volunteer does elsewhere.
- **Agents do the routine work.** Background agents fill shifts and send invitations within the NGO's rules,
  and ask a person when something falls outside them.
- **English and Kannada,** phone-first.

> Everything here is a demo: fictional people and NGOs, simulated AI models and simulated email, calendar
> and SMS. Nothing real is sent, booked or charged.

## Quick start

You need Docker (running), git and make.

```bash
git clone https://github.com/vivekbasappa/seva.git
cd seva
make up
```

`make up` builds the app, creates the database, loads the demo data, starts everything and checks that it works.
You can run it again at any time, for example after `git pull`: it keeps your data. No make? Use
`docker compose up --build`.

Open http://localhost:8000 and pick a demo person from the list. The password for everyone is `seva-demo`.

You can also sign in the way real volunteers will: with a mobile number and a one-time code. SMS is
simulated, so the demo shows the code on screen. Try a new number (for example `98765 43210`) to create
an account with no NGO, or Asha's fictional number `90000 00001` to sign in as her.

| Command | What it does |
|---|---|
| `make up` | Build and deploy in one step |
| `make build` / `make deploy` | The same two steps, one at a time |
| `make status` / `make logs` | See what is running / follow the logs |
| `make smoke` | Check the running app: health, web page, demo sign-in |
| `make down` | Stop the app and keep its data |
| `make fresh` | **Delete** the local data and start again from the original demo |

`make` on its own lists every command. Builds are repeatable: base images are pinned by digest and all
dependencies come from lock files.

## Try the demo

| Sign in as | Role | Try this |
|---|---|---|
| Asha | Volunteer | Join *Tunga Digital Seva*, apply to both Saturday shifts and accept the first offer. The second one is refused, and only Asha sees why. Then check *My calendar* and *Passport*. |
| Lakshmi | Coordinator, Malnad Learning Trust | Open *Sunday story reading for children* to see the **staffing board**: seats filled, who is at each stage (applied, invited, confirmed, waitlist), the coordinator, and a next step for each gap. Open any open shift to see **Suggested volunteers**, ranked with the reasons for each. Offer places, ask the agent to staff a shift, record attendance. |
| Farah | Admin, Tunga Digital Seva | Her roster shows only her NGO's records. |
| Ravi | Volunteer at one NGO, coordinator at the other | Switch between the two with the workspace menu. |
| Nikhil | New volunteer, no NGO yet | Discover opportunities and join an NGO, or **Register an organization**. |
| Priya | Platform reviewer | Approve a newly registered NGO (simulated check). |
| Sunita | Admin, Sahyadri Green Collective (a third NGO, past events only) | Its roster holds verified hours for Asha and Meena. |

**Passport history.** The seed adds about ten weeks of past, coordinator-verified service, so the Passport has
something to show: Asha has hours at Malnad Learning Trust and Sahyadri Green Collective (with one record the
NGO corrected, shown next to the version it replaced), and Ravi, Meena and Arjun have hours too. Nikhil has
none. The Passport shows totals per NGO, where the time went by cause and by skill, and hours by month; tap a
month to list only its records. All of it is fictional and goes through the same verification path as a real
shift.

**Certificates and share links.** On the Passport, each verified record has **View certificate**, a printable
certificate with the issuing NGO's name and a certificate number. Under **Share your verified hours**, Asha picks
which NGOs' records to share and for how long (7 to 365 days), then copies the link, shares it, or shows the QR
code. Open the link in a private window: it shows her name, the activities, dates, hours and status, and never a
phone number or email. **Switch off** stops the link at once. As Lakshmi, **Members → Certificates issued** lists
the NGO's certificates; an administrator can withdraw one with a reason, which takes its hours off Asha's Passport
and off every link she shared. Another NGO can't see or withdraw them.

**QR check-in.** From 30 minutes before a shift until it ends, its page shows **Check-in QR code** (once someone
is confirmed). The code changes every five minutes, so a photo of it stops working. A confirmed volunteer scans it
and taps **I'm here: check in**; the roster then shows when they arrived. Arriving is not hours: the coordinator
still confirms attendance, and only that adds hours to the Passport. The optional location check keeps only
"near the venue" or "not near", never where anyone was.

The yellow bar at the top only exists in the demo. Use it to move the clock forward (for example, to record
attendance after a shift) or to run the agents immediately.

AI models are simulated too. As Farah, open **Settings → AI** to see the provider catalogue: the two
simulated providers work, and real ones (OpenRouter, Indian providers such as Sarvam AI and Krutrim, and
self-hosted AI4Bharat IndicTrans2) are listed as *Planned* with their facts. You can also describe a custom
OpenAI-compatible provider; Seva checks its address but never calls it until a reviewed adapter exists.

Coordinators can start from a sentence. On **Opportunities → Describe a goal**, type what you need in
English or Kannada (for example "ಶನಿವಾರ ಬೆಳಿಗ್ಗೆ 10 ರಿಂದ 12 ಶಿವಮೊಗ್ಗದಲ್ಲಿ ಗಣಿತ ಪಾಠಕ್ಕೆ 5 ಸ್ವಯಂಸೇವಕರು ಬೇಕು").
Seva reads the date, time, number of volunteers, place and skills with fixed rules (no AI) and shows them for
you to edit; anything it couldn't find is marked. Nothing is created until you press **Create and start
the agent**, which publishes the activity and starts staffing it.

An organization can connect **several accounts of the same kind**, for example two mail accounts. Under
**Settings → Connectors**, each account shows who added it, what it can do, when its access expires and what
would happen if you disconnected it. **Use this account for** sends one kind of agent work through that
account (for example volunteer invitations from one inbox and notes to coordinators from another). Anything
not routed uses the default account. Routing picks the account; agent permissions still decide whether the
action is allowed.

Agents write every message with a tested **skill** and pass every action through fixed **checks**. As
Lakshmi, open **Settings → Message skills** to see the seven skills (invitation, reminder, thank-you,
partnership note, certificate, coordinator digest, decision explanation), preview any of them for a
first-time helper, a student, a coordinator or an NSS officer, in English or Kannada, on WhatsApp, SMS or
email, and see the checks that run before and after every action. When the agent staffs a shift, each
invitation email is written in the volunteer's language (Kannada email carries an English copy), and the
activity log names the skill version and every check that ran.

As an admin you can also give a skill your own wording, in English and Kannada. Seva checks it in every
variant before saving (required details present, no contact details, links or promises, the right
language) and it applies only to your organization. **Roll back** returns to the previous version.
Suggested changes from the agents wait in the same place until you accept, edit or dismiss them.

**Insights** starts with **Activity and impact**: seats filled (overall and per activity, last and next
30 days), how many people showed up, verified hours by month and decisions waiting. Tap any number or bar
to see exactly the records it counted; the count always matches. Below that, the learning metrics, measured from stored records and never by AI: the
volunteer funnel (invited → replied → accepted → attended → verified), reply, acceptance, attendance,
no-show and cancellation rates with 95% ranges, time to fill, Steward refusals, duplicate effects (always
0) and model cost per filled place. Rates based on fewer than 30 people say "not enough data". You can
compare two versions of a skill: Seva reports whether B is better, worse or not clearly different, with the
p-value and the chance B is better. This is the evidence the self-learning loop will use later.

**Learning** (admins and coordinators of an NGO) shows Seva's self-learning loop at work. Until real people
use Seva it learns from a **seeded simulation of fictional volunteers**, so the same NGO always gives the same
numbers and nothing messages anyone. Each cycle picks the most promising kinds of idea (reminder time, message
language, how early reminders go out, how much matching weighs reliability, how long offers stay open), checks
each one against the hard limits in code, replays it against held-out simulated runs (it must be better and
must not break quiet hours), and then tries it on a small slice of offers with a no-show guard. Every proposal
ends as **Adopted**, **Unproven**, **Lost**, **Rolled back** (the guard fired), **Rejected** (in replay or by
the hard limits) or **Needs your decision** (default settings are never changed without the admin). The loop
also learns how to improve: kinds of idea that keep failing sink in its ranking, and it widens its test slice or
tightens its guard on its own, only inside fixed bounds. An admin can **Run a learning cycle**, **Pause
learning**, accept or dismiss a sensitive proposal and **Revert** any adopted change in one step; all of it is
audited. In the demo, Lakshmi's Malnad Learning Trust already has five cycles of history showing every outcome. What is learned takes effect where Seva already has the feature: if the admin accepts **Keep offers open 24
hours**, every new offer from that NGO (manual, agent or waitlist) expires after 24 hours instead of 48, and
**Revert** puts 48 back. Reminder time, language and the reliability weight are learned and versioned, and the
screen marks them "not used by agents yet" until reminders and reliability-aware matching ship.

When something keeps failing (a provider is down for every retry, or an agent step keeps erroring), Seva stops
retrying and puts it in **Agent activity → Needs review**. Staff can see the queue; an admin can **Replay** it
(Seva first asks the provider whether it already happened, so nothing is sent twice; at most three replays) or
**Discard** it. Both are written to the audit log. The Overview counts what is waiting.

Every agent lane follows the same seven steps: **observe, plan, authorize, execute, validate, reconcile,
report**. Open any run under **Agent activity** to see, for each lane, which step it is on, the steps it
has walked, its retries, when it will wake up next, what it is waiting for and the evidence it recorded. A
lane that does something must check it against the real records (offers, outbox) before it finishes;
if it doesn't, Seva undoes that pass and retries it.

NGOs can invite people they already know. As Farah, open **Members → Invite someone**, enter a mobile
number or email and a role, and Seva gives you a one-time link to send (sending is simulated). Seva keeps
only a masked hint of the contact. The link adds the person to your organization only if their account has
verified that same number or email; anyone else who opens it gets nothing. Try it: invite 9000000001, then
open the link signed in as Asha (her number is verified) and as Nikhil (it is not).

Admins can protect their accounts with two-step sign-in. Open **Privacy → Two-step sign-in** (or, in an NGO,
**Settings → Two-step sign-in**), add the key to any authenticator app, and enter its 6-digit code. You get eight
recovery codes, shown once. From then on, every new sign-in also asks for a code. The demo has a simulated
authenticator: a "Show the current code" link. Five wrong codes end that sign-in. In production
(`SEVA_ENV=production`), admin tools stay closed until the admin turns it on; set `SEVA_ADMIN_MFA_REQUIRED` to
change that.

The Manager suggests improvements from your NGO's own results, and you stay in charge. As Farah, open
**Decisions → Manager suggestions** and press **Ask the Manager now**. A fresh demo has no reply history yet, so
first add some simulated, labelled reply data with `POST /api/demo/reply-evidence` while signed in as an NGO admin
(the browser test does this). When your own invitation wording gets clearly fewer replies than Seva's standard
wording, or a lane's AI model keeps failing, you get a suggestion with its evidence. Accept, edit or dismiss it;
accepted changes become a new version the lane uses from its next run, and **Roll back** undoes them. The Steward
screens every suggestion first, so one that would widen permissions, budgets or audiences is logged and never shown.
The accept rate per lane is shown under the list.

**Install it on a phone.** Seva is an installable web app: open it in Chrome on Android and choose *Install
app* (on iPhone, Safari → Share → *Add to Home Screen*). It opens without signal. At a venue with no
connection a coordinator can still tap **Present** or **No-show**: the check-in is kept on the phone (only
which placement, the answer, the minutes and the time; never names or sign-in tokens) and sent automatically
when the connection returns. If someone else recorded that person meanwhile, their record is kept and the
phone says so. Seva's data from the server is never stored by the browser.

When the agent staffs a shift, the **scheduling** lane also books it on the organization's (simulated)
calendar. The shift page and the Home table show **Proposed time** until the calendar sends back a receipt,
and only then **Booked**, with the receipt number. If the calendar keeps failing, the booking shows
**Booking failed** and waits in Needs review; it is never shown as booked without that receipt.

Registering an organization is a five-step wizard: **organization** (name, type, region, language, time
zone), **administrator and evidence** (who is responsible, registration number, what the reviewer can
check), **policies** (who can join, how long records are kept, what agents may do on their own),
**integrations** (optional, simulated) and **test and submit**. Each step is saved as you finish it, so you
can close the page and come back to the same step. The test is a dry run of your choices with fictional
volunteers: it sends nothing and calls no AI model, and payments, spending or reaching non-members without a
person's OK always fail it. Only then can you submit to the platform reviewer. If the reviewer asks for a
correction, the same wizard opens again.

Privacy by default: API answers are never cached by the browser, so switching from one NGO's workspace to
another (or signing out) leaves none of the first NGO's data behind.

Your data belongs to you. As any volunteer, open **Privacy → Your data** to download everything Seva holds
about you as one file, correct your name, or delete your account. Deletion hides you from NGOs at once and
gives you 30 days to change your mind; then the worker erases your personal details, cancels future
commitments (the NGO only learns a place opened) and keeps the hours NGOs verified in their totals without
your name.

## Develop without Docker

You need Python 3.13 with [uv](https://docs.astral.sh/uv/), Node 22 and PostgreSQL 16.

```bash
sudo -u postgres psql -f infra/db-init.sql   # once: database roles and the seva database
make setup                                   # install exact, locked dependencies
make reset                                   # create tables and load the demo data
make api                                     # terminal 1: app on http://localhost:8000
make worker                                  # terminal 2: background agents
```

For tests you also need an empty `seva_test` database (`make test` resets and fills it itself):

```bash
sudo -u postgres psql -c "CREATE DATABASE seva_test OWNER seva_owner"
sudo -u postgres psql -d seva_test -c "CREATE EXTENSION btree_gist; GRANT USAGE ON SCHEMA public TO seva_app"
```

## Test

```bash
make test        # everything CI runs
make test-unit   # quick check while you work
make demo        # replays the whole demo story against a running app (stop the worker first)
make e2e         # UI tests in a real browser (needs `make api` running; first run: npx playwright install chromium)
```

`make test` runs the unit, integration and functional suites, a coverage check, the requirements check
(every test names the requirement it covers) and the frontend checks. Every pull request must pass it.

CI also checks that every database migration can be undone and redone and still matches the code, audits
the locked Python and npm production dependencies for known vulnerabilities, runs the browser tests and
builds the Docker image.

## Project layout

```
backend/            Python API, database, agents and tests
  app/domain/       volunteering rules: apply, offer, accept, attend
  app/engine/       agents: Manager, Steward, lanes, outbox, AI gateway
  app/providers/    AI model adapters (simulated)
  app/connectors/   email, calendar, meetings, MCP (simulated)
  tests/            unit/, integration/, functional/
frontend/           React web app (English and Kannada)
  src/styles/       design tokens (colours, type, spacing) from docs/design-system.md
  e2e/              browser tests at phone and desktop sizes
docs/
  requirements/     what Seva must do (numbered requirements)
  architecture/     how it is built: arc42 design, C4 diagrams, decisions (ADRs)
  design-system.md  how Seva looks: tokens, components, accessibility rules
  STATUS.md         what works now and what is next
  BACKLOG.md        priority order
infra/              database setup
```

## Contributing

Read [AGENTS.md](AGENTS.md) first. In short: every change goes through a pull request, comes with tests,
names the requirements it covers, and updates this README if anything here changes. If you use an AI coding
agent, `.claude/` holds hooks that run the fast checks before each commit and skills for common tasks.
