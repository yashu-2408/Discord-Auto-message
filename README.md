# Discord Auto Messenger

This Python script enables automated messaging in a Discord channel, enhancing the experience by sending messages from a chat dataset to mimic human-like behavior.

## Installation

### Local Machine

1. Clone the repository or download the code as a zip file and extract it to a folder.
2. Navigate to the project directory in your terminal:

    ```
    cd /Downloads/Discord-Auto-message/
    ```

3. (Optional) Customize the message content by editing **messages.txt**, adding messages on separate lines. By default, random messages are provided.

## Usage

Execute the script using the following command:

```
python auto.py
```

During execution, you'll be prompted to specify the duration in seconds between each message and the sleep interval after each cycle.

## Options

The script offers the following options:

`--config`: Configure user information by providing user ID, Discord token, Discord channel URL, and Discord channel ID:

```
python auto.py --config
```

`--setC`: Set the channel for message delivery by providing the Discord channel URL and channel ID:

```
python auto.py --setC
```

`--help`: Display help information for the script and its available options:

```
python auto.py --help
```

## Discord reminders on a schedule (GitHub Actions)

`.github/workflows/discord-reminder.yml` posts an `@everyone` reminder to a Discord channel on a cron schedule, using a channel webhook instead of a user token (stable in CI, and not against Discord's terms).

### 1. Create the webhook

1. In Discord: **Server Settings → Integrations → Webhooks → New Webhook**.
2. Pick the channel the reminder should go to, then **Copy Webhook URL**.
3. Treat that URL as a password - anyone with it can post in the channel.

If members still are not pinged, make sure the webhook's channel allows `@everyone` mentions for the webhook (channel permission overrides / integration settings).

### 2. Add it as a repository secret

**Repository → Settings → Secrets and variables → Actions → New repository secret**, named `DISCORD_WEBHOOK_URL`, value = the webhook URL.

Never commit the URL to the repo.

### 3. Edit the reminders

Every reminder lives in **[reminders.json](reminders.json)** with its own time, cadence and message:

```json
{
  "name": "arena-phase-1",
  "time": "13:55",
  "every_days": 1,
  "message": "@everyone Arena phase 1 in 5 mins"
}
```

| Field | Meaning |
| --- | --- |
| `name` | Unique label, also used to send it manually |
| `time` | `HH:MM` in **UTC** (13:55 UTC = 19:25 IST) |
| `every_days` | `1` = every day, `2` = every other day |
| `message` | Text posted to Discord; include `@everyone` for a ping |

Times must be unique. Each reminder also needs a matching `cron` line in the workflow, because that is what wakes GitHub up:

```yaml
    - cron: "55 13 * * *" # arena-phase-1 @ 13:55 UTC
```

Each cron uses `MM HH * * *` for a daily time; no `*/2` cron entries are needed because `every_days: 2` handles alternate days in the script. If a cron fires and no reminder matches its time, the run fails with an explicit message so the mismatch is easy to spot.

GitHub Actions is not a precise timer: runs can start a few minutes late, which matters for "in 5 mins" style announcements. If exact timing is critical, a dedicated scheduler is a better fit.

### 4. Try it

**Actions → Discord Reminder → Run workflow** sends one immediately: enter a `reminder` name from `reminders.json`, or a custom `message` (which takes priority). Leaving both blank does nothing until the next scheduled reminder.

Note: GitHub disables scheduled workflows in public repositories after 60 days without repository activity; re-enable it from the Actions tab if that happens.

## Contributing

If you encounter bugs or have feature requests, please create an issue on GitHub. Pull requests are also appreciated. Don't forget to star this project if you find it useful!
