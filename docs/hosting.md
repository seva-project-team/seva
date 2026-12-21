# Host a review demo

Put Seva on the web so reviewers can try it from a link, with nothing to install. It runs on
[Render](https://render.com)'s free plan as one container (database, API and worker together, ADR-032).

It holds **fictional demo data only**, every AI model and outside service is simulated, and every restart
puts the demo back to its starting state. Never put real people's details into it.

## What the free plan gives you

It costs nothing, and these are its limits:

- **It sleeps.** After 15 minutes with no visitors it stops; the next visit waits about a minute while it
  starts again.
- **It forgets.** Every wake-up, restart or redeploy brings back the original demo. Nothing reviewers do is kept.
- **It is small.** 512 MB of memory and a tenth of a CPU: fine for a handful of reviewers at a time, not a crowd.
- **750 free hours a month** per Render account, enough for one service that sleeps when idle.
- **Singapore.** Render has no India region; Singapore is the closest and adds roughly a tenth of a second
  per page for reviewers in India. Move to an India region before a real pilot.

## Go live (about 10 minutes, once)

1. Sign up at https://render.com with your GitHub account. The free plan needs no card.
2. In Render, choose **New** → **Blueprint**.
3. Connect GitHub when asked, and give Render access to the `seva-project-team/seva` repository.
4. Pick the repository. Render reads `render.yaml` and shows one service, **seva-demo**. Choose **Apply**.
5. Wait for the first build (5 to 10 minutes). When the service shows **Live**, its address is at the top,
   for example `https://seva-demo.onrender.com`.
6. Optional check from a terminal: `infra/demo/smoke.sh https://seva-demo.onrender.com` prints four `ok` lines.

From then on, every merge to `main` redeploys it automatically once CI passes on that commit (Render's
"After CI Checks Pass" auto-deploy). A red `main` is never deployed.

The project's demo is live at **https://seva-demo-444z.onrender.com**.

## What to send reviewers

> Seva is a student project for NGO volunteer management. Try it here: **<your address>**
> Pick any demo person on the sign-in page; the password for everyone is `seva-demo`.
> It may take a minute to wake up. Everything is fictional and simulated, and the demo resets itself,
> so feel free to click anything.

Point them at the [20-minute demo](../README.md#a-20-minute-demo) for a guided tour.

## Good to know

| | |
|---|---|
| Staying awake | Render's Starter plan (paid) keeps it awake: change `plan: free` to `plan: starter` in `render.yaml`, or in the dashboard. |
| Resets | A review is best done in one sitting, because the next reset loses it. |
| Several reviewers at once | They share one demo, so they can see each other's changes until the next reset. |
| Logs | Render dashboard → seva-demo → **Logs**. |
| Turn it off | Render dashboard → seva-demo → **Settings** → **Suspend** (or **Delete**). |

## Run the same container on your laptop

```bash
docker build -f Dockerfile.demo -t seva:demo .
docker run --rm -p 10000:10000 seva:demo      # then open http://localhost:10000
```

For everyday development use `make up` instead (see the README).
