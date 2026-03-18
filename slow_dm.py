"""
Dispensary Slow DM + Auto-Responder — Famasi Africa
---------------------------------------------------
Sends personalised DMs to contacts at a safe rate (30/day).
Also listens for replies (YES/NO) and handles the full conversation
flow automatically within your personal DMs.

Usage:
  python3 slow_dm.py
"""

import csv
import json
import asyncio
import random
import os
import re
from datetime import datetime
from telethon import TelegramClient, events
from telethon.errors import (
    FloodWaitError, UserPrivacyRestrictedError, PeerFloodError,
    UserIsBlockedError, InputUserDeactivatedError
)
from telethon.tl.functions.contacts import ImportContactsRequest
from telethon.tl.types import InputPhoneContact

# ─── CONFIG ───────────────────────────────────────────────────────
API_ID        = 33876241
API_HASH      = "e6cb91bc3878c909c9cab5cf175cd791"
CSV_FILE      = "telegram_Rx Online Pharmacy_20260311_0028_filtered.csv"
DM_LOG_FILE   = "dm_log.json"
BOT_TRACKING  = "bot_interactions.json"

DAILY_LIMIT   = 30          # Max DMs per run (keep at 30 for safety)
DELAY_MIN     = 45          
DELAY_MAX     = 90          
# ──────────────────────────────────────────────────────────────────

# ─── MESSAGES ─────────────────────────────────────────────────────
MSG_INTRO = """Hi {name}, my name is Yemi, and I work with over 600 pharmacies to help them reduce expiries and get connected to new channels to make more money. I got your contact from the Rx Online Pharmacy group. Is this something you'd like to know more about?"""

MSG_YES_PITCH = """So what we've learnt is pharmacies often have to constantly worry about having too much stock and watching it expire, or when they find new ways to make money, they have to jump between many channels to keep their inventory updated, so customers order what they have instead of missing sales by saying "out of stock" everytime.

My job at Famasi is to give you a free tool where you can upload items you want customers to see, and you instantly get a website, a Chowdeck store and a Glovo store, among others. It's free to start, and you only pay when you want to use features like AI.

Do you have other questions or would you like to proceed now?"""

MSG_YES_PROCEED = """To start receiving requests from us, please download the Dispensary app:
👉 https://dub.sh/UseDispensary

Go ahead and register. Once you're set up, please leave me a message here so I can expedite the verification process or help you set up within 24 hours. 🚀"""

MSG_NO = """No worries! Dispensary isn't just for practicing pharmacists.

If you manage or own a pharmacy — even partially — our platform can help grow your customer base online through Chowdeck, Glovo, and your own branded storefront.

Is there someone at your pharmacy I can speak with about this opportunity?"""

MSG_HANDOVER = """Got it! Let me know what questions you have, and I will be happy to answer them right here."""

# ─── TRACKING ─────────────────────────────────────────────────────
def load_dm_log():
    try:
        if os.path.exists(DM_LOG_FILE):
            with open(DM_LOG_FILE, "r") as f:
                return json.load(f)
    except:
        pass
    return {"sent": {}, "failed": {}, "skipped": {}, "state": {}}

def save_dm_log(log):
    with open(DM_LOG_FILE, "w") as f:
        json.dump(log, f, indent=2)

def load_bot_interactions():
    if os.path.exists(BOT_TRACKING):
        with open(BOT_TRACKING, "r") as f:
            return set(json.load(f).keys())
    return set()

client = TelegramClient("telegram_session", API_ID, API_HASH)

# ─── AUTO-REPLY HANDLER ───────────────────────────────────────────
@client.on(events.NewMessage(incoming=True))
async def auto_reply_handler(event):
    if not event.is_private:
        return

    sender = await event.get_sender()
    if not sender:
        return
        
    sender_id = str(sender.id)
    text = event.raw_text.strip().lower()
    
    dm_log = load_dm_log()
    
    # Only interact if we tracked them as sent in the auto-responder state
    if sender_id not in dm_log.get("state", {}):
        return

    state_info = dm_log["state"][sender_id]
    current_state = state_info.get("status", "invited")

    # Only process if we haven't finished with them or marked for manual response
    if current_state in ["done", "manual"]:
        return

    print(f"\n💬 Received reply from {sender.first_name} (State: {current_state}): {text}")

    if current_state == "invited":
        # Broad check for positive responses
        positive_phrases = ["yes", "yep", "yeah", "sure", "proceed", "go ahead", "go on", "listening", "like to", "interested"]
        
        if any(phrase in text for phrase in positive_phrases):
            await event.reply(MSG_YES_PITCH)
            dm_log["state"][sender_id]["status"] = "pitched"
            print(f"  👉 Replied with Pitch.")
            
        elif text in ["no", "nope", "nah", "not interested", "dont"] or "not interested" in text:
            await event.reply(MSG_NO)
            dm_log["state"][sender_id]["status"] = "done"
            print(f"  👉 Replied with Alternative Pitch (NO).")
            
        else:
            # Freeform text, not a clear YES or NO
            dm_log["state"][sender_id]["status"] = "manual"
            print(f"  🛑 Unclear reply. Leaving for manual human response.")

    elif current_state == "pitched":
        if "proceed" in text or "yes" in text or "start" in text or "ready" in text:
            await event.reply(MSG_YES_PROCEED)
            dm_log["state"][sender_id]["status"] = "done"
            print(f"  👉 Replied with Proceed/Download links.")
            
        elif "question" in text or "how" in text or "what" in text or "more" in text or "details" in text:
            await event.reply(MSG_HANDOVER)
            dm_log["state"][sender_id]["status"] = "done"
            print(f"  👉 Replied with Handover for questions.")
            
        else:
            dm_log["state"][sender_id]["status"] = "manual"
            print(f"  🛑 Unclear reply. Leaving for manual human response.")

    save_dm_log(dm_log)


# ─── OUTBOUND DM SENDER JOB ───────────────────────────────────────
async def send_dms_loop():
    print(f"🎯 DM Sender Scheduler Started.")
    print(f"   Will automatically send up to {DAILY_LIMIT} DMs per day, between 10:00 AM and 6:00 PM.\n")

    while True:
        now = datetime.now()
        dm_log = load_dm_log()
        
        # Count how many DMs were sent today
        today_str = now.strftime("%Y-%m-%d")
        sent_today = 0
        for uid, info in dm_log.get("sent", {}).items():
            if info.get("time", "").startswith(today_str):
                sent_today += 1

        # Criteria: Is it past 10 AM, before 6 PM, and have we sent less than the daily limit?
        if 10 <= now.hour < 18 and sent_today < DAILY_LIMIT:
            print(f"\n⏰ Time is {now.strftime('%I:%M %p')}. Starting today's batch ({sent_today}/{DAILY_LIMIT} sent so far).")
            await run_daily_batch(DAILY_LIMIT - sent_today)
        
        # Sleep for 15 minutes before checking the schedule again
        await asyncio.sleep(900)

async def run_daily_batch(limit_for_this_run):
    contracts = []
    with open(CSV_FILE, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            contracts.append(row)

    dm_log = load_dm_log()
    bot_users = load_bot_interactions()

    sent_in_batch = 0
    skipped = 0
    failed = 0

    for contact in contracts:
        if sent_in_batch >= limit_for_this_run:
            print(f"\n✅ Reached limit for this run. Stopping outreach for now.")
            break

        user_id = str(contact.get("user_id", "")).strip()
        username = contact.get("username", "").strip().lstrip("@")
        phone = contact.get("phone", "").strip()
        fname = contact.get("first_name", "").strip()
        name = (fname + " " + contact.get("last_name", "")).strip() or username or phone or "there"

        ident = user_id or username or phone
        
        # Skip if already interacted with bot
        if user_id and str(user_id) in bot_users:
            skipped += 1
            if ident not in dm_log.setdefault("skipped", {}):
                dm_log["skipped"][ident] = {"reason": "used_bot"}
            continue

        # Skip if already DM'd
        if ident in dm_log.get("sent", {}):
            skipped += 1
            continue

        if not ident:
            continue

        try:
            entity = None
            if username:
                entity = await client.get_entity(username)
            elif phone:
                contact_import = InputPhoneContact(client_id=0, phone=phone if phone.startswith("+") else "+" + phone, first_name=fname or "Contact", last_name="")
                result = await client(ImportContactsRequest([contact_import]))
                if result.users:
                    entity = result.users[0]
                else:
                    dm_log.setdefault("failed", {})[ident] = {"reason": "phone_not_resolved"}
                    failed += 1
                    continue
            elif user_id:
                entity = await client.get_entity(int(user_id))

            if not entity:
                continue

            message = MSG_INTRO.format(name=fname or "there")
            await client.send_message(entity, message)

            sent_in_batch += 1
            
            # Save to sent log
            dm_log.setdefault("sent", {})[ident] = {"name": name, "username": username, "time": datetime.now().isoformat()}
            
            # Save state explicitly for auto-responder checking
            resolved_id = str(entity.id)
            dm_log.setdefault("state", {})[resolved_id] = {"status": "invited", "name": name}
            
            save_dm_log(dm_log)

            print(f"  ✉️  [{sent_in_batch}/{limit_for_this_run}] Sent intro DM to {name}")

            delay = random.randint(DELAY_MIN, DELAY_MAX)
            # wait the delay before next send, unless we hit the limit
            if sent_in_batch < limit_for_this_run:
                print(f"       ⏳ Waiting {delay}s...")
                await asyncio.sleep(delay)
                
        except FloodWaitError as e:
            print(f"\n🚨 Flood wait! Telegram says wait {e.seconds}s. Pausing...")
            await asyncio.sleep(e.seconds + 10)
        except PeerFloodError:
            print("\n🚨 PeerFloodError — Telegram has flagged too many messages. STOPPING outreach.")
            break
        except Exception as e:
            print(f"  ❌ Error with {name}: {e}")
            dm_log.setdefault("failed", {})[ident] = {"reason": str(e), "name": name}
            save_dm_log(dm_log)
            failed += 1

    print(f"\n📊 Batch complete. Sent: {sent_in_batch}, Failed: {failed}")
    print(f"🎧 Now listening for replies 24/7 (keep this terminal open). Press Ctrl+C to stop.")

# ─── MAIN ─────────────────────────────────────────────────────────
async def main():
    await client.start()
    print("✅ Connected to Telegram (Auto-Responder Active)\n")
    
    # Start the outbound sending loop in the background
    client.loop.create_task(send_dms_loop())
    
    # Keep the script running to listen and respond to incoming messages
    await client.run_until_disconnected()

if __name__ == '__main__':
    asyncio.run(main())
