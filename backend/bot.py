"""
LeadGen Pro - Google Maps Scraper Backend
FastAPI + WebSocket + Website Deep Scraper
"""

import asyncio
import random
import math
import os
import sys
import re
import warnings
from urllib.parse import quote, urljoin
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from playwright.async_api import async_playwright
from playwright_stealth import Stealth
import uvicorn

# ── Set Playwright browser path ────────────────────────────────────────────
if getattr(sys, 'frozen', False):
    exe_dir = os.path.dirname(sys.executable)
    browsers_path = os.path.join(exe_dir, 'browsers')
    if os.path.exists(browsers_path):
        os.environ['PLAYWRIGHT_BROWSERS_PATH'] = browsers_path

app = FastAPI()
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

active_bot       = None
cancel_requested = False


# ── Fingerprint pools ─────────────────────────────────────────────────────

USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36 Edg/122.0.0.0",
]
VIEWPORTS  = [{"width":1366,"height":768},{"width":1440,"height":900},{"width":1536,"height":864},{"width":1280,"height":720},{"width":1920,"height":1080}]
TIMEZONES  = ["America/New_York","America/Chicago","America/Los_Angeles","America/Denver","Europe/London"]
LOCALES    = ["en-US","en-GB","en-CA","en-AU"]


# ── Human-like helpers ────────────────────────────────────────────────────

async def wait(page, seconds=10.0):
    await asyncio.sleep(seconds + random.uniform(-0.5, 1.5))

async def move_mouse_randomly(page):
    x = random.randint(300, 900)
    y = random.randint(200, 500)
    await page.mouse.move(x, y, steps=random.randint(15, 35))
    await asyncio.sleep(random.uniform(0.3, 0.8))

async def human_scroll_feed(page, amount=500):
    try:
        feed = await page.query_selector("div[role='feed']")
        if feed:
            await feed.evaluate(f"el => el.scrollTop += {amount}")
        else:
            await page.mouse.wheel(0, amount)
    except Exception:
        await page.mouse.wheel(0, amount)
    await asyncio.sleep(2)


# ── Get result cards ──────────────────────────────────────────────────────

async def get_result_cards(page):
    cards = await page.query_selector_all("div[role='feed'] a.hfpxzc, div.Nv2PK a.hfpxzc")
    seen, result = set(), []
    for c in cards:
        try:
            href = await c.get_attribute("href") or ""
            if href and href not in seen:
                seen.add(href)
                result.append((href, c))
        except Exception:
            pass
    return result


# ── Extract place details ─────────────────────────────────────────────────

async def extract_place_details(page):
    data = {"name":None,"phone":None,"website":None,"address":None,"rating":None}

    for _ in range(3):
        try:
            await page.mouse.wheel(0, 200)
            await asyncio.sleep(0.6)
        except Exception:
            pass

    # Name
    for sel in ["h1.DUwDvf","h1[class*='fontHeadlineLarge']","h1"]:
        try:
            el = await page.query_selector(sel)
            if el:
                txt = (await el.inner_text()).strip()
                if txt: data["name"] = txt; break
        except Exception: pass

    # Rating
    for sel in ["div.F7nice span[aria-hidden='true']","div.fontBodyMedium span[aria-hidden='true']","span.ceNzKf","div.F7nice span"]:
        try:
            el = await page.query_selector(sel)
            if el:
                txt = (await el.inner_text()).strip()
                if txt and re.match(r'^\d+\.?\d*$', txt) and float(txt) <= 5.0:
                    data["rating"] = txt; break
        except Exception: pass

    # Phone
    for sel in ["[aria-label^='Phone:']","[data-tooltip='Copy phone number']","button[data-item-id^='phone']","[data-item-id='phone:tel']","button[aria-label*='phone']","button[aria-label*='Phone']"]:
        try:
            el = await page.query_selector(sel)
            if el:
                label = await el.get_attribute("aria-label") or ""
                txt   = (await el.inner_text()).strip()
                phone = label.replace("Phone:","").strip() or txt
                if phone and any(c.isdigit() for c in phone):
                    data["phone"] = phone; break
        except Exception: pass

    # Website
    for sel in ["a[data-item-id='authority']","a[aria-label^='Website']","a[href*='http'][data-item-id]"]:
        try:
            el = await page.query_selector(sel)
            if el:
                href = await el.get_attribute("href")
                if href and href.startswith("http") and "google.com" not in href:
                    data["website"] = href; break
        except Exception: pass

    # Address
    for sel in ["button[data-item-id='address']","[aria-label^='Address']","button[aria-label*='address' i]"]:
        try:
            el = await page.query_selector(sel)
            if el:
                label = await el.get_attribute("aria-label") or ""
                txt   = (await el.inner_text()).strip()
                addr  = label.replace("Address:","").strip() or txt
                if addr and len(addr) > 5:
                    data["address"] = addr; break
        except Exception: pass

    return data


# ── Find Chrome ───────────────────────────────────────────────────────────

def find_chrome():
    candidates = [
        os.path.join(os.path.dirname(sys.executable), 'browsers', 'chromium', 'chrome-win64', 'chrome.exe'),
    ]
    pw_dir = os.path.join(os.path.expanduser('~'), 'AppData', 'Local', 'ms-playwright')
    if os.path.exists(pw_dir):
        for folder in sorted(os.listdir(pw_dir), reverse=True):
            if folder.startswith('chromium'):
                candidates.append(os.path.join(pw_dir, folder, 'chrome-win64', 'chrome.exe'))
    for c in candidates:
        if os.path.exists(c): return c
    return None


# ── Browser factory ───────────────────────────────────────────────────────

async def make_browser(p, headless=True):
    chrome_exe = find_chrome()
    ua       = random.choice(USER_AGENTS)
    viewport = random.choice(VIEWPORTS)
    tz       = random.choice(TIMEZONES)
    locale   = random.choice(LOCALES)

    args = ["--disable-blink-features=AutomationControlled","--no-sandbox","--disable-infobars","--disable-dev-shm-usage","--no-first-run"]
    if headless:
        args.append("--disable-gpu")

    browser = await p.chromium.launch(executable_path=chrome_exe, headless=headless, args=args)
    context = await browser.new_context(
        viewport=viewport, user_agent=ua, locale=locale, timezone_id=tz,
        extra_http_headers={
            "Accept-Language": f"{locale},{locale.split('-')[0]};q=0.9,en;q=0.8",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
        }
    )

    # Stealth patches on context level
    await context.add_init_script("""
        Object.defineProperty(navigator, 'webdriver', { get: () => undefined });
        Object.defineProperty(navigator, 'plugins',   { get: () => [1,2,3,4,5] });
        Object.defineProperty(navigator, 'languages', { get: () => ['en-US','en'] });
        window.chrome = { runtime: {} };
        const cores = [2,4,4,6,8][Math.floor(Math.random()*5)];
        Object.defineProperty(navigator, 'hardwareConcurrency', { get: () => cores });
    """)

    # Also apply playwright_stealth
    page = await context.new_page()
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            Stealth().apply_stealth_sync(page)
    except Exception:
        pass

    return browser, page


# ── Website deep scraper ──────────────────────────────────────────────────

async def scrape_website_details(page, url):
    result = {"email":None,"facebook":None,"instagram":None,"twitter":None,"linkedin":None,"whatsapp":None,"youtube":None,"tiktok":None,"web_phone":None}

    BAD_EMAILS = ['example','test','domain','sentry','noreply','@w3','@schema','@jquery','.png','.jpg','.gif','your@','email@']
    PATTERNS = {
        "facebook":  r'https?://(?:www\.)?facebook\.com/(?!sharer|share|dialog|login|photo|watch)[\w\.\-/]+',
        "instagram": r'https?://(?:www\.)?instagram\.com/[\w\.\-]+',
        "twitter":   r'https?://(?:www\.)?(?:twitter|x)\.com/(?!share|intent|home)[\w\-]+',
        "linkedin":  r'https?://(?:www\.)?linkedin\.com/(?:company|in)/[\w\-]+',
        "youtube":   r'https?://(?:www\.)?youtube\.com/(?:channel|user|c|@)[\w\-]+',
        "tiktok":    r'https?://(?:www\.)?tiktok\.com/@[\w\.]+',
        "whatsapp":  r'https?://(?:api\.)?wa\.me/[\d]+',
    }

    def extract(html, text):
        if not result["email"]:
            emails = re.findall(r'[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}', html)
            emails = [e for e in emails if not any(x in e.lower() for x in BAD_EMAILS)]
            if emails: result["email"] = emails[0]
        for platform, pattern in PATTERNS.items():
            if not result[platform]:
                matches = re.findall(pattern, html)
                if matches: result[platform] = matches[0].rstrip('/?&"\'')
        if not result["web_phone"]:
            for ph in re.findall(r'[\+\(]?[\d][\d\s\.\-\(\)]{5,18}[\d]', text):
                digits = re.sub(r'\D', '', ph)
                if 7 <= len(digits) <= 15:
                    result["web_phone"] = ph.strip(); break

    try:
        await page.goto(url, wait_until="domcontentloaded", timeout=20000)
        await asyncio.sleep(2)
        await page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
        await asyncio.sleep(1)
        extract(await page.content(), await page.inner_text("body"))

        if not result["email"] or not result["facebook"]:
            for path in ['/contact','/contact-us','/about','/about-us']:
                try:
                    await page.goto(urljoin(url, path), wait_until="domcontentloaded", timeout=10000)
                    await asyncio.sleep(1)
                    await page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
                    await asyncio.sleep(0.5)
                    extract(await page.content(), await page.inner_text("body"))
                    if result["email"] and result["facebook"]: break
                except Exception: pass
    except Exception: pass
    return result


# ── Main Google Maps scraper ───────────────────────────────────────────────

async def run_scraper(websocket, niche, location, limit):
    global cancel_requested
    cancel_requested = False
    results, used_hrefs = [], set()

    async def send(msg_type, data):
        try: await websocket.send_json({"type": msg_type, **data})
        except Exception: pass

    search_url = f"https://www.google.com/maps/search/{quote(f'{niche} {location}'.strip())}/"
    await send("status", {"message": "🚀 Launching browser...", "phase": "init"})

    async with async_playwright() as p:
        if not find_chrome():
            await send("error", {"message": "Chrome not found."}); return

        browser, page = await make_browser(p, headless=True)

        await send("status", {"message": f"🌐 Opening Google Maps: {niche} {location}", "phase": "navigating"})
        try:
            await page.goto(search_url, wait_until="domcontentloaded", timeout=120000)
        except Exception as e:
            await send("error", {"message": f"Failed to load Google Maps: {e}"}); await browser.close(); return

        await send("status", {"message": "⏳ Waiting for results...", "phase": "loading"})
        await wait(page, 20)
        await move_mouse_randomly(page)

        cards = await get_result_cards(page)
        await send("status", {"message": f"🔍 Found {len(cards)} cards", "phase": "ready"})

        if len(cards) == 0:
            await human_scroll_feed(page, 300)
            await wait(page, 5)
            cards = await get_result_cards(page)

        if len(cards) == 0:
            await send("error", {"message": "No results found. Try different search terms."}); await browser.close(); return

        result_index, scroll_count = 0, 0

        while len(results) < limit:
            if cancel_requested:
                await send("status", {"message": "⛔ Cancelled by user", "phase": "cancelled"}); break

            cards     = await get_result_cards(page)
            new_cards = [(h, c) for h, c in cards if h not in used_hrefs]

            if result_index >= len(new_cards):
                if scroll_count >= 30:
                    await send("status", {"message": "⚠️ Reached end of results", "phase": "done"}); break
                await send("status", {"message": f"📜 Scrolling for more... (#{scroll_count+1})", "phase": "scrolling"})
                await human_scroll_feed(page, 600)
                scroll_count += 1
                continue

            href, card = new_cards[result_index]
            used_hrefs.add(href)

            remaining = limit - len(results)
            await send("progress", {
                "current": len(results), "total": limit,
                "percent": round((len(results)/limit)*100),
                "eta_seconds": remaining * 60,
                "eta_label": f"~{math.ceil(remaining)} min remaining",
                "message": f"🔍 Opening result {len(results)+1} of {limit}..."
            })

            # ── Click exactly like the original working backup ──
            try:
                await card.scroll_into_view_if_needed()
                await asyncio.sleep(0.5)
                await card.hover()
                await asyncio.sleep(random.uniform(0.4, 0.9))
                await card.click()
            except Exception as e:
                await send("status", {"message": f"⚠️ Click failed: {e}", "phase": "skip"})
                result_index += 1; continue

            await wait(page, 10)
            await move_mouse_randomly(page)

            place_data = await extract_place_details(page)
            place_data["result_number"] = len(results) + 1

            if any([place_data["name"], place_data["phone"], place_data["website"], place_data["address"]]):
                results.append(place_data)
                await send("lead", {"lead": place_data, "index": len(results), "total": limit})
                await send("status", {"message": f"✅ Got: {place_data['name'] or 'Unknown'}", "phase": "scraped"})
            else:
                await send("status", {"message": "⚠️ No data found — skipping", "phase": "skip"})

            result_index += 1

            if len(results) < limit:
                await send("status", {"message": "🔙 Going back...", "phase": "navigating"})
                try:
                    back_btn = await page.query_selector("button[aria-label='Back'], button[jsaction*='back']")
                    if back_btn:
                        await back_btn.hover()
                        await asyncio.sleep(0.5)
                        await back_btn.click()
                    else:
                        await page.go_back()
                except Exception:
                    await page.go_back()
                await wait(page, 10)
                await move_mouse_randomly(page)

        await send("complete", {"total": len(results), "leads": results, "message": f"✅ Completed! Extracted {len(results)} leads."})
        await asyncio.sleep(3)
        await browser.close()


# ── Website scraper ───────────────────────────────────────────────────────

async def run_website_scraper(websocket, leads):
    global cancel_requested
    cancel_requested = False

    async def send(msg_type, data):
        try: await websocket.send_json({"type": msg_type, **data})
        except Exception: pass

    websites = [(i, l) for i, l in enumerate(leads) if l.get("website")]
    total = len(websites)
    if total == 0:
        await send("ws_complete", {"message": "No websites to scrape.", "leads": leads}); return

    await send("status", {"message": f"🌐 Starting website scraper for {total} sites...", "phase": "init"})

    async with async_playwright() as p:
        if not find_chrome():
            await send("error", {"message": "Chrome not found."}); return

        browser, page = await make_browser(p, headless=True)

        for done, (idx, lead) in enumerate(websites):
            if cancel_requested: break
            url = lead["website"]
            await send("status", {"message": f"🌐 Visiting: {url[:40]}...", "phase": "navigating"})
            await send("ws_progress", {
                "current": done+1, "total": total,
                "percent": round(((done+1)/total)*100),
                "message": f"🔍 Scraping: {url[:50]}..."
            })
            try:
                extra = await scrape_website_details(page, url)
                leads[idx].update(extra)
                found = [k for k,v in extra.items() if v]
                await send("ws_lead_update", {"index": idx, "extra": extra, "name": lead.get("name","Unknown")})
                await send("status", {
                    "message": f"✅ {lead.get('name','Unknown')}: {', '.join(found) if found else 'nothing found'}",
                    "phase": "scraped"
                })
            except Exception as e:
                await send("status", {"message": f"⚠️ Failed {url[:30]}: {str(e)[:50]}", "phase": "skip"})
            await asyncio.sleep(random.uniform(1.5, 3.0))

        await browser.close()

    await send("ws_complete", {"total": total, "leads": leads, "message": f"✅ Website scraping done! {total} sites visited."})


# ── WebSocket endpoint ─────────────────────────────────────────────────────

@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    global active_bot, cancel_requested
    await websocket.accept()
    try:
        while True:
            data   = await websocket.receive_json()
            action = data.get("action")
            if action == "start":
                niche    = data.get("niche", "")
                location = data.get("location", "")
                limit    = int(data.get("limit", 10))
                eta = limit * 60
                await websocket.send_json({"type": "eta_init", "eta_seconds": eta, "eta_label": f"~{math.ceil(eta/60)} min estimated"})
                active_bot = asyncio.create_task(run_scraper(websocket, niche, location, limit))
            elif action == "scrape_websites":
                leads = data.get("leads", [])
                active_bot = asyncio.create_task(run_website_scraper(websocket, leads))
            elif action == "cancel":
                cancel_requested = True
                if active_bot: active_bot.cancel()
                await websocket.send_json({"type": "cancelled", "message": "Bot cancelled."})
    except WebSocketDisconnect:
        cancel_requested = True
        if active_bot: active_bot.cancel()


@app.get("/health")
async def health():
    return {"status": "ok"}


if __name__ == "__main__":
    if getattr(sys, 'frozen', False):
        uvicorn.run(app, host="127.0.0.1", port=8765, log_config=None, access_log=False)
    else:
        uvicorn.run(app, host="127.0.0.1", port=8765, log_level="error")