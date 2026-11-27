#!/usr/bin/env python3
"""Send scheduled reminder messages to a Discord channel through a webhook.

Reminders live in reminders.json. Each one has:
  name        unique label, also usable for manual runs
  time        "HH:MM" in UTC, matching a cron entry in the workflow
  every_days  1 = every day, 2 = every other day
  message     the text sent to Discord (mention @everyone if you want a ping)

The workflow fires one cron per reminder and passes the cron that triggered
the run in REMINDER_CRON, so the right message is sent at the right minute.

Environment variables:
  DISCORD_WEBHOOK_URL  required - the channel's incoming webhook URL
  REMINDER_CRON        the cron that fired, e.g. "55 13 * * *"
  REMINDER_MESSAGE     optional - send this text immediately instead
  REMINDER_NAME        optional - send this reminder by name immediately
  REMINDERS_FILE       optional - defaults to reminders.json
  REMINDER_NOW         optional - "YYYY-MM-DDTHH:MM" UTC, for testing
"""

import json
import os
import sys
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone

DEFAULT_REMINDERS_FILE = "reminders.json"
DEFAULT_MESSAGE = (
    "@everyone \N{ALARM CLOCK} **Reminder!** "
    "Please take a moment to check in on the channel and your tasks."
)
MAX_CONTENT_LENGTH = 2000


def log(text):
    print(f"[{datetime.now(timezone.utc):%Y-%m-%d %H:%M:%S} UTC] {text}")


def parse_clock(value):
    try:
        hours, minutes = (int(part) for part in str(value).split(":"))
    except ValueError:
        raise ValueError(f"time {value!r} is not in HH:MM format")
    if not (0 <= hours < 24 and 0 <= minutes < 60):
        raise ValueError(f"time {value!r} is out of range")
    return hours, minutes


def clock_of(reminder):
    hours, minutes = parse_clock(reminder["time"])
    return f"{hours:02d}:{minutes:02d}"


def parse_cron_clock(cron):
    """Return (hour, minute) for a daily cron such as '55 13 * * *'."""
    fields = str(cron).split()
    if len(fields) != 5:
        raise ValueError(f"cron {cron!r} must have five fields, e.g. '55 13 * * *'")

    minute, hour, day_of_month, month, day_of_week = fields
    if (day_of_month, month, day_of_week) != ("*", "*", "*"):
        raise ValueError(
            f"cron {cron!r} must be a daily schedule; only 'MM HH * * *' is supported"
        )

    try:
        hours, minutes = int(hour), int(minute)
    except ValueError:
        raise ValueError(f"cron {cron!r} must use plain numbers for hour and minute")
    if not (0 <= hours < 24 and 0 <= minutes < 60):
        raise ValueError(f"cron {cron!r} has an out-of-range hour or minute")

    return hours, minutes


def load_reminders(path):
    with open(path, encoding="utf-8") as file:
        reminders = json.load(file)

    if not isinstance(reminders, list) or not reminders:
        raise ValueError(f"{path} must contain a non-empty list of reminders")

    seen_names = set()
    seen_times = set()
    for index, reminder in enumerate(reminders, start=1):
        where = f"{path} entry {index}"
        if not isinstance(reminder, dict):
            raise ValueError(f"{where} must be an object")

        name = str(reminder.get("name", "")).strip()
        message = str(reminder.get("message", "")).strip()
        if not name or not message:
            raise ValueError(f"{where} needs a name and a message")
        if name in seen_names:
            raise ValueError(f"{where} reuses the name {name!r}")
        seen_names.add(name)

        clock = clock_of(reminder)
        if clock in seen_times:
            raise ValueError(f"{where} reuses the time {clock}")
        seen_times.add(clock)

        every_days = reminder.get("every_days", 1)
        if every_days not in (1, 2):
            raise ValueError(f"{where} has every_days={every_days!r}; use 1 or 2")

    return reminders


def current_time():
    override = os.environ.get("REMINDER_NOW", "").strip()
    if not override:
        return datetime.now(timezone.utc).replace(second=0, microsecond=0)

    parsed = datetime.fromisoformat(override.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc).replace(second=0, microsecond=0)


def is_send_day(reminder, day):
    """Every-other-day reminders send on even day numbers, skip odd ones."""
    if reminder.get("every_days", 1) == 2:
        return day.toordinal() % 2 == 0
    return True


def build_payload(message):
    message = message.strip() or DEFAULT_MESSAGE
    if len(message) > MAX_CONTENT_LENGTH:
        # Discord rejects content longer than 2000 characters.
        message = message[: MAX_CONTENT_LENGTH - 1] + "\N{HORIZONTAL ELLIPSIS}"

    return {
        "content": message,
        # Webhooks only parse user mentions by default, so @everyone has to be
        # allowed explicitly or the reminder renders without notifying anyone.
        "allowed_mentions": {"parse": ["everyone"]},
    }


def send(webhook_url, message):
    if "?wait=true" not in webhook_url:
        webhook_url += ("&" if "?" in webhook_url else "?") + "wait=true"

    request = urllib.request.Request(
        webhook_url,
        data=json.dumps(build_payload(message)).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "User-Agent": "DiscordAutoReminder/1.0",
        },
        method="POST",
    )

    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            response.read()
            log(f"Reminder sent (HTTP {response.status}).")
    except urllib.error.HTTPError as error:
        body = error.read().decode("utf-8", errors="replace")
        log(f"Discord rejected the reminder: HTTP {error.code} {body}")
        return False

    return True


def main():
    webhook_url = os.environ.get("DISCORD_WEBHOOK_URL", "").strip()
    if not webhook_url:
        log(
            "DISCORD_WEBHOOK_URL is not set. Add the channel's webhook URL as a "
            "repository secret named DISCORD_WEBHOOK_URL."
        )
        return 1

    path = os.environ.get("REMINDERS_FILE", DEFAULT_REMINDERS_FILE)
    try:
        reminders = load_reminders(path)
    except (OSError, ValueError, json.JSONDecodeError) as error:
        log(f"Could not load reminders: {error}")
        return 1

    message_override = os.environ.get("REMINDER_MESSAGE", "").strip()
    if message_override:
        log("Sending the manual reminder message.")
        return 0 if send(webhook_url, message_override) else 1

    name_override = os.environ.get("REMINDER_NAME", "").strip()
    if name_override:
        matches = [r for r in reminders if r["name"] == name_override]
        if not matches:
            known = ", ".join(sorted(clock_of(r) + " " + r["name"] for r in reminders))
            log(f"No reminder named {name_override!r}. Available: {known}")
            return 1
        log(f"Sending reminder {name_override!r} manually.")
        return 0 if send(webhook_url, matches[0]["message"]) else 1

    cron = os.environ.get("REMINDER_CRON", "").strip()
    if not cron:
        known = ", ".join(sorted(clock_of(r) + " " + r["name"] for r in reminders))
        log(f"Nothing selected. Add a REMINDER_NAME, or run on schedule. Available: {known}")
        return 0

    try:
        hours, minutes = parse_cron_clock(cron)
    except ValueError as error:
        log(f"Bad REMINDER_CRON: {error}")
        return 1

    now = current_time()
    scheduled = now.replace(hour=hours, minute=minutes)
    if scheduled > now:
        # A run delayed past midnight still belongs to the previous day.
        scheduled -= timedelta(days=1)

    clock = f"{hours:02d}:{minutes:02d}"
    matches = [r for r in reminders if clock_of(r) == clock]
    if not matches:
        log(
            f"No reminder in {path} is set for {clock} UTC (cron {cron!r}). "
            "Keep the cron entries and reminder times in sync."
        )
        return 1

    due = [r for r in matches if is_send_day(r, scheduled.date())]
    if not due:
        log(f"Skipping {clock} UTC reminder; it repeats every other day and today is an odd day.")
        return 0

    failed = False
    for reminder in due:
        log(f"Sending {reminder['name']!r} for the {clock} UTC slot.")
        if not send(webhook_url, reminder["message"]):
            failed = True

    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
