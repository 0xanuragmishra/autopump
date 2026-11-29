"""
Autopump - core bumper (Playwright)
------------------------------------------------
Uses the OFFICIAL free Bump button on your own trade thread.
Free bump rule (OwnedCore Rules / FAQ, verified 29 Nov 2026):
  - Free bumps are limited to once every 6 hours
  - Paid bump on the live thread page = 550 CoreCoins
    (FAQ says 500, live page says 550 - live page wins)
  - Autobump = 525 CoreCoins, every 6 hours - also paid
This code NEVER clicks the paid bump (?do=bumpthread) or
autobump (?do=bumpthreadauto), NEVER posts a "bump" reply
and NEVER uses multiple accounts - it only clicks the
FREE Bump control in the #bump-thread-free section, once
per thread per 6h + 5 min safety buffer.

VERIFIED 29 Nov 2026 in the user's own Chrome (logged in as
aum0x, thread "[Selling] ChatGPT Plus for Sale"):
  - Bump is NOT in Thread Tools (only Email / Subscribe there)
  - Yellow Trade Options bar at top: "Bump Thread" (#bump-thread)
    and "Free Bump" (#bump-thread-free)
  - Quick Actions: "Bump Thread (Cost: 550CC)" = PAID, do not click
  - Beside it: "Next Free Bump available in: 5:54:28" - while this
    countdown shows, there is NO free-bump button (its href is
    javascript://). Only when the countdown is gone does the
    free button appear.
  - Paid endpoint:  .../thread.html?do=bumpthread
  - Autobump endpoint: .../thread.html?do=bumpthreadauto

How it works:
  1. Chromium (headless) opens ownedcore.com
  2. Logs in with your OwnedCore username/password
     (keeps the session in storage_state.json so it does not
      log in on every run)
  3. Opens each thread URL you added in the dashboard
  4. Checks the "Next Free Bump available in:" countdown first -
     if it is showing, it stops (cooldown) and clicks NOTHING
  5. Otherwise clicks ONLY the Free Bump control
  6. Records success / cooldown / error in the log

If OwnedCore changes the button, the run is logged as
`no_button_found` with a screenshot - it will NOT guess
and post anything.
"""
import os, re, time, json
from datetime import datetime, timezone

BASE = "https://www.ownedcore.com/forums"
LOGIN_URL = f"{BASE}/login.php?do=login"
STATE_FILE = os.path.join(os.path.dirname(__file__), "storage_state.json")
SCREENSHOT_DIR = os.path.join(os.path.dirname(__file__), "screenshots")
os.makedirs(SCREENSHOT_DIR, exist_ok=True)

def now_iso():
    return datetime.now(timezone.utc).isoformat()

def _log(msg):
    print(f"[bumper {datetime.now(timezone.utc).strftime('%H:%M:%S')}] {msg}", flush=True)

def _is_logged_in(page, username=""):
    try:
        body = page.content()
        # vBulletin shows a logout link / "Welcome, <name>" when logged in
        if "log out" in body.lower() or "logout" in body.lower():
            return True
        if username and username.lower() in body.lower():
            # weak signal on its own, only used together with logout check above
            pass
        # Top navbar "Welcome" text
        if re.search(r"welcome", body, re.I):
            return True
    except Exception:
        pass
    return False

def _try_totp(secret):
    if not secret:
        return None
    try:
        import pyotp
        return pyotp.TOTP(secret).now()
    except Exception as e:
        _log(f"TOTP failed: {e}")
        return None

def login(page, username, password, totp_secret=""):
    """Log in. Returns (ok, message). Assumes page is a Playwright page."""
    page.goto(BASE + "/", wait_until="domcontentloaded", timeout=60000)
    page.wait_for_timeout(2000)
    if _is_logged_in(page, username):
        _log("Already logged in (saved session)")
        return True, "already logged in"

    page.goto(LOGIN_URL, wait_until="domcontentloaded", timeout=60000)
    page.wait_for_timeout(2000)

    # vBulletin 4 login fields: vb_login_username / vb_login_password
    user_sel = "input[name='vb_login_username'], input[name='username'], #navbar_username"
    pass_sel = "input[name='vb_login_password'], input[name='password'], #navbar_password"
    try:
        page.fill(user_sel, username, timeout=10000)
        page.fill(pass_sel, password, timeout=10000)
    except Exception as e:
        return False, f"login form not found: {e}"

    # 2FA (Google Authenticator) if the site asks for it
    # The field is usually named 'otp' / 'twofactor' - fill only if present.
    code = _try_totp(totp_secret)
    if code:
        for sel in ["input[name='otp']", "input[name='twofactor']", "input[name='googleauth']"]:
            try:
                if page.locator(sel).count():
                    page.fill(sel, code)
                    break
            except Exception:
                pass

    # Submit - try the login button, fall back to Enter
    clicked = False
    for sel in [
        "input[type='submit'][value*='Log in' i]",
        "input[name='s']",
        "button:has-text('Log in')",
        "input[type='submit']",
    ]:
        try:
            if page.locator(sel).first.count():
                page.locator(sel).first.click(timeout=5000)
                clicked = True
                break
        except Exception:
            continue
    if not clicked:
        page.keyboard.press("Enter")
    page.wait_for_timeout(4000)

    if _is_logged_in(page, username):
        try:
            page.context.storage_state(path=STATE_FILE)
        except Exception:
            pass
        return True, "logged in OK"
    # Check for an error message on the page
    try:
        txt = page.locator("body").inner_text(timeout=5000)[:500]
        if "incorrect" in txt.lower() or "invalid" in txt.lower() or "banned" in txt.lower():
            return False, f"login rejected: {txt[:200]}"
    except Exception:
        pass
    return False, "login failed - check username/password (or 2FA / captcha). See screenshot."

def _free_cooldown_text(page):
    """Return the 'Next Free Bump available in: H:MM:SS' text if shown, else ''."""
    try:
        body = page.locator("body").inner_text(timeout=5000)
        m = re.search(r"Next Free Bump available in:\s*([0-9:]+)", body, re.I)
        return m.group(0) if m else ""
    except Exception:
        return ""

def _is_paid_control(el):
    """True if this element is the PAID bump / autobump - never click those."""
    try:
        href = (el.get_attribute("href") or "").lower()
        if "do=bumpthread" in href or "do=bumpthreadauto" in href:
            return True
        txt = (el.inner_text(timeout=2000) or "").lower()
        if "cost" in txt or "cc" in txt or "550" in txt or "525" in txt or "automatic bump" in txt:
            return True
    except Exception:
        pass
    return False

def find_and_click_bump(page):
    """
    Find ONLY the official FREE Bump control and click it.
    Returns (found: bool, detail: str) - found=False with a
    'cooldown:' detail means: do not retry, the site says wait.
    """
    # 0) Cooldown first - if the countdown is showing, click NOTHING.
    cd = _free_cooldown_text(page)
    if cd:
        return False, f"cooldown: {cd} - free button is hidden until then"

    # 1) Free Bump section (#bump-thread-free) - the only safe place to click.
    #    Click the tab/anchor first so the section is visible, then its button.
    try:
        tab = page.locator("a[href='#bump-thread-free'], a:has-text('Free Bump')")
        if tab.count():
            tab.first.click(timeout=5000)
            page.wait_for_timeout(1500)
    except Exception:
        pass
    for sel in ["#bump-thread-free a", "#bump-thread-free button",
                "a:has-text('Free Bump')", "button:has-text('Free Bump')"]:
        try:
            loc = page.locator(sel)
            for i in range(loc.count()):
                el = loc.nth(i)
                if _is_paid_control(el):
                    continue
                href = (el.get_attribute("href") or "")
                if href.startswith("javascript:"):
                    continue  # countdown placeholder, not a real button
                if el.is_visible():
                    txt = (el.inner_text(timeout=2000) or "").strip()
                    el.click(timeout=5000)
                    page.wait_for_timeout(3000)
                    return True, f"clicked FREE Bump control: '{txt or sel}'"
        except Exception:
            continue

    # 2) Generic scan, but ONLY for an element whose text is exactly
    #    "Free Bump" / "Bump for free" and which is NOT a paid control.
    try:
        found = page.evaluate("""() => {
            const els = [...document.querySelectorAll('a,button,input')];
            for (const e of els) {
                const t = (e.innerText||e.value||'').trim().toLowerCase();
                const href = (e.getAttribute('href')||'').toLowerCase();
                if (href.includes('do=bumpthread') || href.includes('do=bumpthreadauto')) continue;
                if (href.startsWith('javascript:')) continue;
                if (t === 'free bump' || t === 'bump for free' || t === 'free bump thread') {
                    if (t.includes('cost') || t.includes('cc')) continue;
                    e.click(); return (e.innerText||e.value||'').trim();
                }
            }
            return null;
        }""")
        if found:
            page.wait_for_timeout(3000)
            return True, f"clicked FREE Bump via scan: '{found}'"
    except Exception:
        pass

    return False, ("no FREE Bump button found - either still on cooldown "
                   "(check the countdown) or OwnedCore changed the button. "
                   "Paid bump was NOT clicked.")

def bump_one_thread(thread_url, username, password, totp_secret="", headless=True):
    """
    Bump a single thread. Returns dict:
      {ok, status, message, at}
    status: bumped | cooldown | no_button_found | login_failed | error
    """
    from playwright.sync_api import sync_playwright

    result = {"ok": False, "status": "error", "message": "", "at": now_iso()}
    slug = re.sub(r"[^a-z0-9]+", "-", thread_url.lower()).strip("-")[-40:] or "thread"
    shot = os.path.join(SCREENSHOT_DIR, f"{slug}-{int(time.time())}.png")

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=headless, args=["--no-sandbox"])
        ctx_kwargs = {}
        if os.path.exists(STATE_FILE):
            ctx_kwargs["storage_state"] = STATE_FILE
        context = browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36",
            **ctx_kwargs,
        )
        page = context.new_page()
        try:
            ok, msg = login(page, username, password, totp_secret)
            if not ok:
                try: page.screenshot(path=shot)
                except Exception: pass
                result.update(status="login_failed", message=msg)
                return result

            page.goto(thread_url, wait_until="domcontentloaded", timeout=60000)
            page.wait_for_timeout(2500)
            title = ""
            try: title = page.title()
            except Exception: pass

            found, detail = find_and_click_bump(page)
            try: page.screenshot(path=shot)
            except Exception: pass
            if not found:
                if detail.startswith("cooldown:"):
                    result.update(ok=True, status="cooldown",
                        message=f"{detail}. Thread title: {title}. Paid bump NOT clicked.")
                    return result
                result.update(status="no_button_found",
                    message=f"{detail}. Thread title: {title}. Screenshot saved. "
                            "OwnedCore may have changed the button - check the screenshot, do not retry blindly.")
                return result

            # After clicking, read the page for success / cooldown wording
            try:
                body = page.locator("body").inner_text(timeout=5000).lower()
            except Exception:
                body = ""
            if any(w in body for w in ["already bumped", "wait", "6 hours", "cooldown", "too soon", "try again later"]):
                # Could be a cooldown notice - treat as cooldown, not failure
                # unless the thread visibly moved to top (can't prove from text alone)
                result.update(status="cooldown",
                    message=f"Bump clicked but site shows a wait/cooldown notice. Detail: {detail}")
                result["ok"] = True  # attempted correctly, site throttled it
                return result

            result.update(ok=True, status="bumped",
                message=f"Bumped OK. {detail} Thread: {title}")
            return result
        except Exception as e:
            try: page.screenshot(path=shot)
            except Exception: pass
            result.update(status="error", message=f"{type(e).__name__}: {e}")
            return result
        finally:
            try: context.close()
            except Exception: pass
            browser.close()

def test_login(username, password, totp_secret="", headless=True):
    """Quick login check without bumping anything."""
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=headless, args=["--no-sandbox"])
        context = browser.new_context()
        page = context.new_page()
        try:
            ok, msg = login(page, username, password, totp_secret)
            return ok, msg
        finally:
            context.close(); browser.close()
