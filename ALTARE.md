# Altare par deploy karo - Autopump

**Ha, ho sakta hai - tumhare console me live check kar liya hai (29 Nov 2026).**
Kuch bhi create / deploy / pay nahi kiya gaya, sirf explore kiya.

## Tumhara Altare account (console se verified)
- Logged in: Ranjeet, team "Default team", plan **Always Free**, balance **70 bolts**
- Apps: **0 apps** abhi - "No apps yet"
- Free resources (console): 4 GiB memory / 125% CPU / 40 GiB disk / **2 app slots**
  (Docs/public pricing me team pool 6 GB / 150% CPU / 10 GB disk / up to 4 servers likha hai -
  console wale figures hi deploy ke time dikhenge, wahi mano.)
- Region: **Stockholm hi free region available hai.** Singapore, Osaka, N. Virginia, Oregon,
  Frankfurt, Toronto me "No capacity" dikh raha tha; London, Sydney, Mumbai Plus exclusive hain.

## Important correction - Free par always-on guarantee nahi mila
Pehle maine docs se "no idle sleep" bola tha. Console check me ye clear hua:
- Plan table me hibernation wali row sirf **"Game server hibernation"** ke liye hai -
  Free = idle par hibernate, Plus/Business = "Never, always on".
- Apps ke liye idle-sleep ke baare me docs me kuch nahi mila - **unverified hai.**
Isliye app par sirf internal scheduler par bharosa mat karo. Is version me
**`/run-bump` endpoint** add kar diya hai, aur Altare ke **Schedules cron** se
har 6h par usko call karwana hai - cron hi bump trigger karega, app sota bhi ho to
cron call par jaag kar kaam karega (aur agar phir bhi na jaage to log me dikhega).
Agar bilkul pakka always-on chahiye to Altare Plus $7.99/month hai.

## Recommended tareeka: GitHub repo + Dockerfile (sabse simple)
Altare docs: "If your repo has a Dockerfile, Altare builds and runs it."
Is repo me `Dockerfile` (Playwright base image) aur `Procfile` dono hain.

### Step 1 - GitHub par dalo
1. Is folder ko GitHub repo me push karo (main branch). `.env` / `app.db` kabhi push mat karo.
2. Altare → Apps → **+ Create app** → **GitHub** tab → Connect GitHub → repo select karo.
   Ya Template tab → "Or deploy any public repository" me repo URL dalo.
   (Docker image tab bhi hai - uske liye pehle GHCR image publish karni padegi,
   `.github/workflows/docker-publish.yml` usi ke liye hai. GitHub route me uski zarurat nahi.)

### Step 2 - Create app wizard (4 steps)
1. **Software:** Python select karo (Python 3.13 default; 3.14 / 3.12 / 3.11 bhi hain).
   Wizard me Dockerfile / build / start command nahi mangta - repo ka Dockerfile dekh kar build karega.
2. **Region:** Stockholm (free me yahi available hai)
3. **Details:** App name (lowercase, digits, hyphens), **Memory 4 GiB / CPU 125% poora do**
   (Chromium RAM-heavy hai, 512 MB kam padega), Replicas 1, Public internet ON.
4. **Review → Create app** (pehle check me ye button click nahi kiya gaya tha).

### Step 3 - Env vars set karo
App → Deployments → Settings (ya `altr env set`) me ye dalo:
- `ADMIN_PASSWORD` = dashboard ka password
- `SECRET_KEY` = koi lamba random string
- `CRON_SECRET` = koi lamba random string (Schedules cron isi se `/run-bump` call karega)
- `OC_USERNAME` = aum0x
- `OC_PASSWORD` = tumhara OwnedCore password
- `BUMP_INTERVAL_HOURS` = `6`
- `PORT` = Altare khud set karta hai; app `0.0.0.0:$PORT` par sunti hai (pehle se aisa hi hai)
Env vars encrypted store hote hain, max 200 vars / 32 KB.

### Step 4 - Schedules cron lagao (har 6 ghante)
App → **Schedules** → New schedule:
- Cron: `0 */6 * * *` (har 6 ghante, Free me minimum interval 5 min hai, 6h aaram se fit hai;
  Free me 5 cron jobs milte hain)
- URL: `https://<tumhara-app-url>/run-bump?key=<CRON_SECRET>`
  Ya POST with header `X-Cron-Secret: <CRON_SECRET>`
- Ye endpoint bina secret ke 403 dega, isliye secret URL me hi rahega - use kisi ko mat bhejo.

### Step 5 - Dashboard se thread add karo
App ka URL kholo (`https://<app-name>.go.altare.global` jaisa) → dashboard password dalo →
apne OwnedCore thread ka URL add karo → Test Login se check karo → done.
Push karoge to GitHub branch par auto-redeploy hoga.

## Dusra tareeka: Docker image tab
Apps → New app → **Docker image** → Image: `ghcr.io/<username>/autopump:latest` → Check.
Iske liye pehle GitHub Actions se image GHCR par public publish karni hogi.
Port 5000, Data folder `/app` (is se `app.db` aur login session redeploy ke baad bhi bachte hain),
variables wahi upar wali. Linux/amd64 only, no privileged mode, sirf TCP, 1 public port Free par.

## Altare par kya dhyaan rakho
- Files `data` folder ke bahar redeploy par replace ho jati hain - isliye Data folder `/app` rakho.
- OwnedCore login: pehli baar Cloudflare check aa sakta hai. Agar login fail ho to
  dashboard ke logs + screenshots check karo.
- Credentials kabhi code / git me mat dalo - sirf Altare Variables me.
- Edge Function is kaam ka nahi hai (10-second limit, per-request) - use mat lena.
- Workstation Beta alag cheez hai (poora Ubuntu machine) - is app ke liye zarurat nahi.
