# Autopump

Tumhare OwnedCore trade threads ko **har 6 ghante me FREE bump** karne wala app.
Sirf official Bump button click karta hai - koi "bump" reply post nahi karta, koi multiple account nahi.

## Verified facts (29 Nov 2026, tumhare Chrome me live check)
- OwnedCore Rules: *"Free bumps are limited to once every six (6) hours."*
- OwnedCore FAQ: *"You can bump your own thread (500 points) & get on first page… You can also BUMP for free every 6 hours or set thread to autobump."*
- **Live page par paid bump = 550 CoreCoins** (FAQ me 500 likha hai, live page 550 leta hai - live page hi sahi hai). Autobump = 525 CC, har 6h.
- Tumhara account: **aum0x**, balance 427 CC - paid bump (550 CC) ke liye kam hai, isliye app sirf FREE bump karta hai, paid kabhi click nahi karta.
- Tumhara thread jo check kiya: "[Selling] ChatGPT Plus for Sale 🔥 Cheap Subscription | Instant Delivery" - us par free bump ka countdown `Next Free Bump available in: 5:54:28` dikh raha tha, isliye us time free button tha hi nahi.
- **Bump button kahan hai:** Thread Tools me NAHI hai (wahan sirf Email / Subscribe hai). Upar yellow Trade Options bar me "Bump Thread" (#bump-thread) aur "Free Bump" (#bump-thread-free) hai. Jab tak countdown chal raha hai, free button hidden rehta hai (href `javascript://` hota hai).
- Paid endpoint: `.../thread.html?do=bumpthread` - app isko kabhi click nahi karta. Autobump: `?do=bumpthreadauto` - ye bhi nahi.
- Max Thread Rule: regular member max 3 threads first page par, Premium Seller max 5.
- Site vBulletin 4.2.3 hai, isliye app Playwright (real Chromium) se button click karta hai - koi guess API nahi.
- Note: pehli load par Cloudflare "Just a moment..." check aaya tha, jo Chrome me clear ho gaya. Server (headless) par bhi kabhi aisa check aa sakta hai - tab run `login_failed` / screenshot ke saath log hoga.

## Kaise kaam karta hai
1. Dashboard kholo, OwnedCore login save karo (ya deploy env me `OC_USERNAME` / `OC_PASSWORD` dalo)
2. Apne thread ka poora URL add karo - jaise `https://www.ownedcore.com/forums/mmo-trading-market/general-trading-buy-sell-trade/XXXXXX-title.html`
3. Scheduler har 6h + 5 min buffer par chalega, har thread ko ek-ek karke bump karega, log me result likhega.
4. `Bump now` se manual test kar sakte ho (6h rule phir bhi apply hota hai - cooldown me hoga to skip karega).
5. `Test Login` se bina bump kiye login check karo.

## Deploy - Render (tumne "Altare" likha tha, Render/Railway dono ke liye ready hai)
### Option A: Render (recommended, Blueprint)
1. Is folder ko GitHub repo me push karo (`.env` / `app.db` / `storage_state.json` kabhi push mat karo - `.gitignore` me hai).
2. Render dashboard → New → Blueprint → repo select karo → `render.yaml` se service ban jayegi.
3. Environment me ye set karo:
   - `OC_USERNAME`, `OC_PASSWORD` - tumhara OwnedCore login
   - `ADMIN_PASSWORD` - dashboard ka password (render.yaml auto-generate karta hai, use copy kar lo)
   - `SECRET_KEY` - auto-generate hota hai
4. **Important:** Free plan 15 min idle ke baad sleep karta hai, to 6h scheduler miss ho jayega. Isliye **Starter plan ($7/mo, always-on)** lo, ya Railway / VPS use karo.

### Option B: Railway
1. Railway → New Project → GitHub repo → Dockerfile detect ho jayega.
2. Variables me wahi env vars dalo. Railway hamesha-on rehta hai.

### Option C: VPS / Docker (khud ka server)
```bash
docker build -t ownedcore-bump .
docker run -d -p 5000:5000 \
  -e ADMIN_PASSWORD='...' -e SECRET_KEY='...' \
  -e OC_USERNAME='...' -e OC_PASSWORD='...' \
  -v $(pwd)/data:/app/data ownedcore-bump
# Note: is code me DB app folder me banta hai; VPS par volume mount karna ho to app.db ko persist rakho.
```

### Local test
```bash
pip install -r requirements.txt
playwright install chromium
cp .env.example .env   # values bharo
python app.py          # http://localhost:5000
```

## Safety / Rules - padh lo, warna account ban ho sakta hai
- Sirf **apne** threads bump karo, har 6h me ek baar se zyada nahi (app khud 6h05m buffer rakhta hai).
- Multiple accounts / friends se bump karwana OwnedCore rules me mana hai - ye app aisa kuch nahi karta.
- Agar OwnedCore button badal de ya login me captcha/2FA aaye, to run `no_button_found` / `login_failed` log hoga + screenshot `screenshots/` me milega. Tab manually check karo, blind retry mat karo.
- Proxies / VPN OwnedCore par mana hai (Rules: "use of proxies/VPN is cause for account closure") - isliye app koi proxy use nahi karta, seedha tumhare server IP se login karta hai. Apne ghar ke IP se alag datacenter IP se login karna bhi risk ho sakta hai - pehle `Test Login` karo, aur agar OwnedCore login alert bheje to samajh jao.
- Credentials kabhi git / chat me mat dalo - sirf host ke Environment Variables ya dashboard Settings (encrypted) me.

## Files
- `app.py` - Flask dashboard + APScheduler (har 6h)
- `bumper.py` - Playwright login + Bump button click
- `templates/` - dashboard UI
- `requirements.txt`, `Dockerfile`, `render.yaml`, `.env.example`

## Agar Bump button na mile
`bumper.py` me `find_and_click_bump()` sirf #bump-thread-free section ka FREE button click karta hai. Agar countdown dikh raha hai to wo kuch click nahi karta - `cooldown` log karta hai. Agar button ka location badal jaye to run `no_button_found` + screenshot dega, paid button kabhi click nahi hoga.
