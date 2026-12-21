# Seva

Seva helps NGOs organise volunteers. It is a student project (VTU, Shivamogga).

- **One volunteer, one account, many NGOs.** A volunteer signs up once, helps several NGOs, and keeps one
  calendar and one Passport of verified hours across all of them.
- **Each NGO is private.** An NGO sees only its own people and shifts, never what a volunteer does elsewhere.
- **Agents do the routine work.** Background agents staff shifts, write invitations and book calendars within
  the NGO's rules, and ask a person when something falls outside them.
- **It learns, within limits.** Seva measures how its work turns out, tests small improvements and keeps only
  what helps. Hard limits in code stop it from ever widening its own powers.
- **English and Kannada,** phone-first, installable, and it works without signal at the venue.

> Everything here is a demo: fictional people and NGOs, simulated AI models and simulated email, calendar
> and SMS. Nothing real is sent, booked or charged.

**Contents:** [Quick start](#quick-start) · [What Seva does](#what-seva-does) · [A 20-minute demo](#a-20-minute-demo)
· [Feature guide](#feature-guide) · [Develop without Docker](#develop-without-docker) · [Test](#test) ·
[Project layout](#project-layout) · [Contributing](#contributing) · [License](#license)

## Quick start

You need Docker (running), git and make.

```bash
git clone https://github.com/seva-project-team/seva.git
cd seva
make up
```

`make up` builds the app, creates the database, loads the demo data, starts everything and checks that it works.
You can run it again at any time, for example after `git pull`: it keeps your data. No make? Use
`docker compose up --build`.

Open http://localhost:8000 and pick a demo person from the list. The password for everyone is `seva-demo`.
Then follow [A 20-minute demo](#a-20-minute-demo).

**Try it online:** https://seva-demo-444z.onrender.com (free hosting: the first visit after a quiet spell takes
about a minute, and the demo resets itself).

**Want your own copy online?** Put it online for free in about 10 minutes:
[docs/hosting.md](docs/hosting.md). The hosted demo uses the same fictional data and resets itself.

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

## What Seva does

| For | What they get |
|---|---|
| Volunteers | Discover activities, apply, accept offers; one calendar across NGOs that refuses double bookings privately; a Passport of verified hours with printable certificates, expiring share links and QR, and share cards for social media; self check-in at the venue; a plain-words view of what each NGO receives; download, correct or delete their data. |
| NGO coordinators | Turn a sentence ("need 5 maths volunteers Saturday 10 to 12") into an activity; a staffing board per shift; ranked suggested volunteers with reasons; offers, waitlist, attendance (also offline); a check-in QR code; Insights with real numbers and drill-down; a Share button that posts an activity or the month's impact to WhatsApp and other apps. |
| NGO admins | Members and invitations, certificates issued (and withdrawn), connectors and AI accounts, message skills in their own wording, agent permissions, Manager suggestions to accept or dismiss, and the Learning page. |
| The platform | A five-step registration wizard for new NGOs and a reviewer who approves them; a discovery agent that finds NGOs Seva is missing and drafts invitations that the reviewer approves one by one (simulated). |
| Agents | A Manager that plans, lanes that act (matching, invitations, scheduling, communications), a Steward that checks every action against the NGO's policy, a dead-letter queue for what keeps failing, and a bounded self-learning loop. |

## A 20-minute demo

Open http://localhost:8000 and pick a person from the list (password `seva-demo`). The yellow bar at the top
exists only in the demo: use it to move the clock forward or to run the agents now.

| Sign in as | Who they are |
|---|---|
| Asha | Volunteer at Malnad and Sahyadri, about to join Tunga; verified phone number |
| Lakshmi | Admin and coordinator, Malnad Learning Trust |
| Farah | Admin, Tunga Digital Seva Foundation |
| Ravi | Volunteer at Malnad, coordinator at Tunga |
| Nikhil | New volunteer, no NGO yet |
| Sunita | Admin, Sahyadri Green Collective (past events only) |
| Priya | Platform reviewer |

**1. One volunteer, two NGOs (Asha, 4 minutes).**
Join *Tunga Digital Seva*, apply to both Saturday shifts and accept the first offer. The second one is refused
because it overlaps, and only Asha sees why. Open **My calendar** to see all her NGOs in one place.

**2. The Passport (Asha, 3 minutes).**
Open **Passport**: about ten weeks of verified hours at two NGOs, by cause, skill and month (tap a month to list
its records), and one record an NGO corrected, shown next to the version it replaced. Open **View certificate**
on any record. Under **Share your verified hours**, make a 7-day link, open it in a private window (name,
activities, hours and status, never a phone number or email), then **Switch off** and reload it. Finally open
**Privacy**: **What an organization sees** lists, in plain words, exactly what an NGO receives and what it never
does.

**3. Staffing a shift (Lakshmi, 5 minutes).**
On **Opportunities → Describe a goal**, type "ಶನಿವಾರ ಬೆಳಿಗ್ಗೆ 10 ರಿಂದ 12 ಶಿವಮೊಗ್ಗದಲ್ಲಿ ಗಣಿತ ಪಾಠಕ್ಕೆ 5 ಸ್ವಯಂಸೇವಕರು ಬೇಕು"
(or the English version). Seva reads the details with fixed rules, you check them, and **Create and start the
agent** publishes it. Open *Sunday story reading for children* to see the **staffing board** (seats filled, who
is at each stage, a next step for every gap) and **Suggested volunteers** ranked with reasons. Open **Agent
activity** to follow a run step by step.

**4. At the venue (Lakshmi, 3 minutes).**
From 30 minutes before a shift with a confirmed volunteer, its page shows **Check-in QR code**: the volunteer
scans it with their own phone and taps **I'm here: check in**, and the roster shows when they arrived. (To try it
now, describe a goal that starts within half an hour, offer a place and accept it as the volunteer.) On *Sunday
story reading*, Meena is confirmed: press **+1 day** in the yellow bar until the shift is over and record her
attendance. Only that adds hours to her Passport. Under **Members → Certificates issued**, withdraw a certificate
with a reason and it leaves the volunteer's Passport and every link they shared.

**5. How Seva improves (Lakshmi, 3 minutes).**
**Insights** shows seats filled, show-up, hours by month and the learning metrics, every number tappable down to
the records it counted. **Learning** shows the self-learning loop: five cycles of history on simulated
volunteers, where the reply rate went from about 30% to 60%. Read why each proposal was adopted, kept unproven,
rejected in replay, rolled back by the no-show guard or blocked by the hard limits. Accept or dismiss the one that
needs your decision, **Revert** an adopted change, **Run a learning cycle**, or **Pause learning**.

**6. Running an NGO (Farah, 2 minutes).**
**Members → Invite someone** with Asha's number `9000000001`, then open the link as Asha (it works) and as Nikhil
(it doesn't). **Settings → Connectors** shows each account, who added it and what it may do; connect a second
mail account and route invitations through it. **Settings → AI** lists the simulated providers and the planned
real ones. **Decisions → Manager suggestions** holds changes the Manager proposes from Tunga's own results (see
[Manager suggestions](#manager-suggestions) for how to give it demo data first).

**Also try:** Ravi switching between his two workspaces; Nikhil choosing **Register an organization** and
Priya approving it; Priya's **Agency review → Find NGOs** (the discovery agent); signing in with a mobile number and a one-time code (the demo shows the code on screen;
Asha's number is `90000 00001`); installing Seva on a phone and recording attendance in airplane mode; **Share** on a
Discover card, then opening that link in a private window; **Discover → Map**.

## Feature guide

Each feature in a few lines, with where to find it.

### Passport history

The seed adds about ten weeks of past, coordinator-verified service, so the Passport has
something to show: Asha has hours at Malnad Learning Trust and Sahyadri Green Collective (with one record the
NGO corrected, shown next to the version it replaced), and Ravi, Meena and Arjun have hours too. Nikhil has
none. The Passport shows totals per NGO, where the time went by cause and by skill, and hours by month; tap a
month to list only its records. All of it is fictional and goes through the same verification path as a real
shift.

### Certificates and share links

On the Passport, each verified record has **View certificate**, a printable
certificate with the issuing NGO's name and a certificate number. Under **Share your verified hours**, Asha picks
which NGOs' records to share and for how long (7 to 365 days), then copies the link, shares it, or shows the QR
code. Open the link in a private window: it shows her name, the activities, dates, hours and status, and never a
phone number or email. **Switch off** stops the link at once. As Lakshmi, **Members → Certificates issued** lists
the NGO's certificates; an administrator can withdraw one with a reason, which takes its hours off Asha's Passport
and off every link she shared. Another NGO can't see or withdraw them.

### Marketplace map

On **Discover**, switch from **List** to **Map**. Each circle is a taluk with public activities, placed at the
taluk's centre and never at a venue. The number is how many activities it has; tap one to see them and open or
share each. Seva draws the map itself from a short list of taluk centres (`backend/app/data/taluks.json`), so no
map tiles or outside map service load, and **Same results as a list** below the map holds everything, including
online activities. On **Insights**, **Where volunteers and activities are** adds how many discoverable volunteers live
in each taluk; fewer than 10 is shown only as "fewer than 10". The seed has activities in Shivamogga, Bhadravathi
and Thirthahalli.

### Social share cards

Seva never posts anywhere itself: **Share** opens the phone's own share sheet (WhatsApp, Instagram, mail) with a
card picture and a link, and on a computer it copies the link. **Save picture** keeps the square card as a PNG.
Three cards, each showing only what is already public or yours:

- **An activity.** On Discover (and on an NGO's public, published activities) **Share** makes a card with the title,
  NGO, area, next date and places left. Its link, `/o/<id>`, opens without an account and gives chat apps a
  proper preview; the venue, meeting link and who signed up are never on it, and a members-only or draft activity
  has no public link.
- **Your hours.** After Asha creates a share link on the Passport, **Make a share card** turns that link into a card
  with her name, hours and latest activity. The card links to the share link, so **Switch off** stops it too.
- **An NGO's month.** **Insights → Share this month's impact** shows verified hours, activities and volunteers for a
  month. Fewer than 10 volunteers is shown as "fewer than 10", so nobody can be singled out.

Set `SEVA_PUBLIC_BASE_URL` (for example `https://seva.example.org`) so link previews carry the public address;
without it Seva uses the address the request came in on.

### QR check-in

From 30 minutes before a shift until it ends, its page shows **Check-in QR code** (once someone
is confirmed). The code changes every five minutes, so a photo of it stops working. A confirmed volunteer scans it
and taps **I'm here: check in**; the roster then shows when they arrived. Arriving is not hours: the coordinator
still confirms attendance, and only that adds hours to the Passport. The optional location check keeps only
"near the venue" or "not near", never where anyone was.

### Goals in plain language

Coordinators can start from a sentence. On **Opportunities → Describe a goal**, type what you need in
English or Kannada (for example "ಶನಿವಾರ ಬೆಳಿಗ್ಗೆ 10 ರಿಂದ 12 ಶಿವಮೊಗ್ಗದಲ್ಲಿ ಗಣಿತ ಪಾಠಕ್ಕೆ 5 ಸ್ವಯಂಸೇವಕರು ಬೇಕು").
Seva reads the date, time, number of volunteers, place and skills with fixed rules (no AI) and shows them for
you to edit; anything it couldn't find is marked. Nothing is created until you press **Create and start
the agent**, which publishes the activity and starts staffing it.

### AI providers

AI models are simulated too. As Farah, open **Settings → AI** to see the provider catalogue: the two
simulated providers work, and real ones (OpenRouter, Indian providers such as Sarvam AI and Krutrim, and
self-hosted AI4Bharat IndicTrans2) are listed as *Planned* with their facts. You can also describe a custom
OpenAI-compatible provider; Seva checks its address but never calls it until a reviewed adapter exists.

### Connectors and routing

An organization can connect **several accounts of the same kind**, for example two mail accounts. Under
**Settings → Connectors**, each account shows who added it, what it can do, when its access expires and what
would happen if you disconnected it. **Use this account for** sends one kind of agent work through that
account (for example volunteer invitations from one inbox and notes to coordinators from another). Anything
not routed uses the default account. Routing picks the account; agent permissions still decide whether the
action is allowed.

### Message skills and checks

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

### Insights

**Insights** starts with **Activity and impact**: seats filled (overall and per activity, last and next
30 days), how many people showed up, verified hours by month and decisions waiting. Tap any number or bar
to see exactly the records it counted; the count always matches. Below that, the learning metrics, measured from stored records and never by AI: the
volunteer funnel (invited → replied → accepted → attended → verified), reply, acceptance, attendance,
no-show and cancellation rates with 95% ranges, time to fill, Steward refusals, duplicate effects (always
0) and model cost per filled place. Rates based on fewer than 30 people say "not enough data". You can
compare two versions of a skill: Seva reports whether B is better, worse or not clearly different, with the
p-value and the chance B is better. This is the evidence the self-learning loop uses (see Learning).

### Learning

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

### Manager suggestions

The Manager suggests improvements from your NGO's own results, and you stay in charge. As Farah, open
**Decisions → Manager suggestions** and press **Ask the Manager now**. A fresh demo has no reply history yet, so
first add some simulated, labelled reply data with `POST /api/demo/reply-evidence` while signed in as an NGO admin
(the browser test does this). When your own invitation wording gets clearly fewer replies than Seva's standard
wording, or a lane's AI model keeps failing, you get a suggestion with its evidence. Accept, edit or dismiss it;
accepted changes become a new version the lane uses from its next run, and **Roll back** undoes them. The Steward
screens every suggestion first, so one that would widen permissions, budgets or audiences is logged and never shown.
The accept rate per lane is shown under the list.

### Agent runs and Needs review

Every agent lane follows the same seven steps: **observe, plan, authorize, execute, validate, reconcile,
report**. Open any run under **Agent activity** to see, for each lane, which step it is on, the steps it
has walked, its retries, when it will wake up next, what it is waiting for and the evidence it recorded. A
lane that does something must check it against the real records (offers, outbox) before it finishes;
if it doesn't, Seva undoes that pass and retries it.

When something keeps failing (a provider is down for every retry, or an agent step keeps erroring), Seva stops
retrying and puts it in **Agent activity → Needs review**. Staff can see the queue; an admin can **Replay** it
(Seva first asks the provider whether it already happened, so nothing is sent twice; at most three replays) or
**Discard** it. Both are written to the audit log. The Overview counts what is waiting.

### Calendar booking

When the agent staffs a shift, the **scheduling** lane also books it on the organization's (simulated)
calendar. The shift page and the Home table show **Proposed time** until the calendar sends back a receipt,
and only then **Booked**, with the receipt number. If the calendar keeps failing, the booking shows
**Booking failed** and waits in Needs review; it is never shown as booked without that receipt.

### Invitations

NGOs can invite people they already know. As Farah, open **Members → Invite someone**, enter a mobile
number or email and a role, and Seva gives you a one-time link to send (sending is simulated). Seva keeps
only a masked hint of the contact. The link adds the person to your organization only if their account has
verified that same number or email; anyone else who opens it gets nothing. Try it: invite 9000000001, then
open the link signed in as Asha (her number is verified) and as Nikhil (it is not).

### Finding new NGOs (discovery agent)

As Priya, open **Agency review → Find NGOs** and press **Find organizations**. The agent reads a *fictional*
public registry (`backend/app/data/fictional_ngo_registry.json`) and suggests organizations whose cause volunteers
on Seva are asking for and that Seva doesn't cover yet. Each suggestion says why, for example "fewer than 10
volunteers on Seva are interested in education; only 1 NGO on Seva offers it". The list of organizations it did
not suggest says why too: already on Seva, asked not to be contacted, stale entry, or nobody asking for that cause.

Each suggestion comes with a first message in Kannada and English. Priya can edit it, then **Approve and send
(simulated)**, **Skip**, or **Never contact**. Nothing goes out without that approval, at most 5 first messages
a day, and in this demo nothing leaves Seva at all: the **Simulated mailbox copy** shows what would have been
sent. **Open the invitation as the organization would** shows the organization's page. It can **Register with these
details**, which pre-fills the wizard and still goes through Priya's review, or say **No thanks, don't contact us
again**. That puts it on the do-not-contact list for good. A real registry (for example NGO Darpan) and real
outreach need the project lead's go-ahead.

### NGO network and co-hosting

As Lakshmi (admin, Malnad), open **Network**. Sahyadri Green has asked to connect; read its note and press
**Accept** or **Decline**. Once connected, each NGO sees the other's *public* activities, the same cards anyone can
open from a share link. Volunteer names, contacts and hours are never shared, and row-level security limits each
connection to the two NGOs in it. **Ask to connect** sends a request to another verified NGO, with an optional
note (no phone numbers or email addresses; empty sends a short standard note).

A connected admin can **Send co-host invitation** for one of their own published public activities. When the
partner presses **Co-host it**, the public activity page says "Together with ...". **End connection** (two
steps) works from either side and ends any co-hosting with it. Coordinators such as Ravi can see the page but
not act. Code: `backend/app/engine/network.py`, `frontend/src/components/NgoNetwork.tsx` (REQ-NGO-009).

### Registering an organization

Registering an organization is a five-step wizard: **organization** (name, type, region, language, time
zone), **administrator and evidence** (who is responsible, registration number, what the reviewer can
check), **policies** (who can join, how long records are kept, what agents may do on their own),
**integrations** (optional, simulated) and **test and submit**. Each step is saved as you finish it, so you
can close the page and come back to the same step. The test is a dry run of your choices with fictional
volunteers: it sends nothing and calls no AI model, and payments, spending or reaching non-members without a
person's OK always fail it. Only then can you submit to the platform reviewer. If the reviewer asks for a
correction, the same wizard opens again.

### Two-step sign-in

Admins can protect their accounts with two-step sign-in. Open **Privacy → Two-step sign-in** (or, in an NGO,
**Settings → Two-step sign-in**), add the key to any authenticator app, and enter its 6-digit code. You get eight
recovery codes, shown once. From then on, every new sign-in also asks for a code. The demo has a simulated
authenticator: a "Show the current code" link. Five wrong codes end that sign-in. In production
(`SEVA_ENV=production`), admin tools stay closed until the admin turns it on; set `SEVA_ADMIN_MFA_REQUIRED` to
change that.

### Offline and installable

Seva is an installable web app: open it in Chrome on Android and choose *Install
app* (on iPhone, Safari → Share → *Add to Home Screen*). It opens without signal. At a venue with no
connection a coordinator can still tap **Present** or **No-show**: the check-in is kept on the phone (only
which placement, the answer, the minutes and the time; never names or sign-in tokens) and sent automatically
when the connection returns. If someone else recorded that person meanwhile, their record is kept and the
phone says so. Seva's data from the server is never stored by the browser.

### Privacy and your data

Privacy by default: API answers are never cached by the browser, so switching from one NGO's workspace to
another (or signing out) leaves none of the first NGO's data behind.

Your data belongs to you. As any volunteer, open **Privacy → Your data** to download everything Seva holds
about you as one file, correct your name, or delete your account. Deletion hides you from NGOs at once and
gives you 30 days to change your mind; then the worker erases your personal details, cancels future
commitments (the NGO only learns a place opened) and keeps the hours NGOs verified in their totals without
your name.

**What an organization sees.** **Privacy → What an organization sees** shows, in plain words and in your
language, the fields an NGO receives when you join or apply (your name, skills, languages and causes, as you set
them on your Profile) and lists what it never receives: your email, phone number, locality, the other NGOs you
belong to, your calendar and other commitments, and your assistant settings. Accounts made only for NGO staff have no volunteer profile, so their personal pages say
that nothing is shared rather than showing an error.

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
infra/              database setup; demo/ starts the one-container hosted demo
Dockerfile.demo     the hosted review demo image; render.yaml deploys it (docs/hosting.md)
```

## Contributing

Read [AGENTS.md](AGENTS.md) first. In short: every change goes through a pull request, comes with tests,
names the requirements it covers, and updates this README if anything here changes. If you use an AI coding
agent, `.claude/` holds hooks that run the fast checks before each commit and skills for common tasks.

## License

Proprietary. Copyright (c) 2026 Siri Sanicum, all rights reserved. The code is private for now: no use, copying or
distribution without written consent. See [LICENSE](LICENSE).
