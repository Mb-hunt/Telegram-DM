import csv
import asyncio
from telethon import TelegramClient
from telethon.tl.functions.messages import GetDialogsRequest
from telethon.tl.functions.channels import GetParticipantsRequest
from telethon.tl.types import (
    ChannelParticipantsSearch,
    InputPeerEmpty,
    UserStatusOnline,
    UserStatusRecently,
    UserStatusOffline,
)
from datetime import datetime

# ─── YOUR CREDENTIALS ─────────────────────────────────────────────
API_ID   = 33876241 # Replace with your api_id (integer)
API_HASH = "e6cb91bc3878c909c9cab5cf175cd791"         # Replace with your api_hash (string)
# ──────────────────────────────────────────────────────────────────

client = TelegramClient("telegram_session", API_ID, API_HASH)


async def list_groups():
    """Fetch all groups/channels the user belongs to."""
    await client.get_dialogs()  # cache dialogs
    groups = []
    async for dialog in client.iter_dialogs():
        if dialog.is_group or dialog.is_channel:
            groups.append(dialog)
    return groups


async def extract_members(group):
    """Extract all members from a group/channel by scanning message history."""
    members_dict = {}
    print(f"\n📥 Extracting senders from messages in: {group.name}")
    print("⏳ This will take some time for large groups...\n")

    count = 0
    # Iterate over all messages
    async for message in client.iter_messages(group):
        count += 1
        if count % 5000 == 0:
            print(f"  📜 Processed {count} messages... Found {len(members_dict)} unique senders.")

        sender = message.sender
        if not sender:
            continue

        if hasattr(sender, 'id') and sender.id not in members_dict:
            # User kind
            if hasattr(sender, 'first_name'):
                status = ""
                if hasattr(sender, 'status'):
                    if isinstance(sender.status, UserStatusOnline):
                        status = "Online"
                    elif isinstance(sender.status, UserStatusRecently):
                        status = "Recently"
                    elif isinstance(sender.status, UserStatusOffline):
                        last = sender.status.was_online
                        status = last.strftime("%Y-%m-%d %H:%M") if last else "Offline"

                members_dict[sender.id] = {
                    "user_id":    sender.id,
                    "first_name": getattr(sender, 'first_name', '') or "",
                    "last_name":  getattr(sender, 'last_name', '') or "",
                    "username":   f"@{sender.username}" if getattr(sender, 'username', None) else "",
                    "phone":      getattr(sender, 'phone', "") or "",
                    "is_bot":     "Yes" if getattr(sender, 'bot', False) else "No",
                    "last_seen":  status,
                }
            else:
                # Channel or Group
                members_dict[sender.id] = {
                    "user_id":    sender.id,
                    "first_name": getattr(sender, 'title', "Unknown"),
                    "last_name":  "",
                    "username":   f"@{sender.username}" if getattr(sender, 'username', None) else "",
                    "phone":      "",
                    "is_bot":     "Channel",
                    "last_seen":  "",
                }

    members = list(members_dict.values())
    print(f"  ✅ {len(members)} unique members captured total from {count} messages.")
    return members


def save_csv(members, group_name):
    """Save members list to CSV."""
    safe_name = "".join(c for c in group_name if c.isalnum() or c in " _-").strip()
    filename = f"telegram_{safe_name}_{datetime.now().strftime('%Y%m%d_%H%M')}.csv"

    with open(filename, "w", newline="", encoding="utf-8") as f:
        fieldnames = ["user_id", "first_name", "last_name", "username", "phone", "is_bot", "last_seen"]
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(members)

    return filename


async def main():
    await client.start()
    print("✅ Connected to Telegram\n")

    # List all groups
    print("🔍 Fetching your groups and channels...\n")
    groups = await list_groups()

    if not groups:
        print("❌ No groups found.")
        return

    # Display numbered list
    print("📋 Your Groups & Channels:")
    print("-" * 50)
    for i, g in enumerate(groups):
        member_count = getattr(g.entity, "participants_count", "?")
        print(f"  [{i + 1}] {g.name}  ({member_count} members)")
    print("-" * 50)

    # Let user pick
    while True:
        try:
            choice = int(input("\nEnter the number of the group to extract: "))
            if 1 <= choice <= len(groups):
                break
            print(f"Please enter a number between 1 and {len(groups)}")
        except ValueError:
            print("Please enter a valid number.")

    selected = groups[choice - 1]

    # Extract
    members = await extract_members(selected)

    if not members:
        print("⚠️  No members found. You may not have admin access to pull the full list.")
        print("💡 Try the browser console script instead (scrapes from message history).")
        return

    # Save
    filename = save_csv(members, selected.name)
    print(f"\n🎉 Done! {len(members)} members extracted.")
    print(f"📁 Saved to: {filename}")
    print(f"   (File is in the same folder where you ran this script)")


if __name__ == '__main__':
    asyncio.run(main())
