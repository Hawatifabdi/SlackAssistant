# 🤖 Personal Assistant Slack Bot

A production-ready Slack bot that acts as your personal task manager. Send it a message like *"remind me to submit the report tomorrow at 5pm"* and it will save the task, schedule reminders, and send you a DM when it's due.

---

## ✨ Features

| Feature | Description |
|---|---|
| **Natural Language Parsing** | Understands "today", "tomorrow", "next Friday", "7pm", "14:00" |
| **Task Creation** | Create tasks from plain English messages |
| **Inbox** | Tasks without a date go to your inbox for later scheduling |
| **Reminders** | Automatic DMs at 30min before, at due time, 15min overdue, 1hr overdue |
| **Interactive Buttons** | Done / Snooze 15m / Snooze 1h / Tomorrow buttons on reminders |
| **Daily Agenda** | Good morning message with today's tasks (configurable time) |
| **Weekly Review** | Sunday summary of completed, pending, and overdue tasks |
| **Slash Commands** | `/today`, `/upcoming`, `/tasks`, `/inbox`, `/help` |

---

## 📁 Project Structure

```
slack-assistant/
├── app.py                    # Entry point — starts everything
├── requirements.txt
├── .env.example
├── .env                      # Your secrets (never commit this!)
├── assistant.db              # SQLite database (auto-created)
├── assistant.log             # Log file (auto-created)
│
├── database/
│   └── db.py                 # DB connection + schema creation
│
├── models/
│   └── task.py               # Data access layer (CRUD for tasks/inbox)
│
├── handlers/
│   ├── message_handler.py    # Parses DM messages → creates tasks
│   ├── command_handler.py    # /slash commands + text commands (done, move)
│   └── action_handler.py     # Button click handlers (Done, Snooze, Tomorrow)
│
├── services/
│   ├── formatter.py          # Builds Slack Block Kit message payloads
│   └── reminder_service.py   # Reminder logic + snooze/move helpers
│
├── schedulers/
│   └── scheduler.py          # APScheduler setup (reminders, agenda, review)
│
└── utils/
    └── nlp_parser.py         # Natural language date/time parser
```

---

## 🚀 Setup Guide

### Step 1: Create a Slack App

1. Go to [https://api.slack.com/apps](https://api.slack.com/apps)
2. Click **Create New App** → **From scratch**
3. Name it "Personal Assistant" and choose your workspace

### Step 2: Enable Socket Mode

1. In your app settings, go to **Socket Mode** (left sidebar)
2. Toggle **Enable Socket Mode** ON
3. Give the token a name (e.g. "socket-token") and click **Generate**
4. Copy the `xapp-...` token → this is your `SLACK_APP_TOKEN`

### Step 3: Configure Bot Token Scopes

1. Go to **OAuth & Permissions** → **Bot Token Scopes**
2. Add these scopes:
   - `chat:write` — send messages
   - `im:write` — send DMs
   - `im:read` — read DMs
   - `im:history` — read DM history
   - `commands` — add slash commands

### Step 4: Install the App to Your Workspace

1. Go to **OAuth & Permissions** → click **Install to Workspace**
2. Copy the `xoxb-...` token → this is your `SLACK_BOT_TOKEN`

### Step 5: Register Slash Commands

In **Slash Commands**, add these (Request URL can be anything when using Socket Mode):

| Command | Description |
|---|---|
| `/today` | Tasks due today |
| `/upcoming` | Tasks in the next 7 days |
| `/tasks` | All pending tasks |
| `/inbox` | Inbox (tasks without a date) |
| `/help` | Show help |

### Step 6: Enable Event Subscriptions

1. Go to **Event Subscriptions** → toggle ON
2. Under **Subscribe to bot events**, add:
   - `message.im` — receive DMs

### Step 7: Enable Interactivity

1. Go to **Interactivity & Shortcuts** → toggle ON
2. The Request URL can be anything (we use Socket Mode)

### Step 8: Set Up Your Local Environment

```bash
# Clone or download the project
cd slack-assistant

# Create a virtual environment
python3 -m venv venv
source venv/bin/activate        # On Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt

# Copy the example env file and fill in your tokens
cp .env.example .env
```

Edit `.env`:
```env
SLACK_BOT_TOKEN=xoxb-your-actual-token
SLACK_APP_TOKEN=xapp-your-actual-token
SLACK_USER_ID=U1234567890       # Your Slack user ID
TIMEZONE=America/New_York       # Your timezone
DAILY_AGENDA_TIME=08:00         # When to send the morning agenda
```

**Finding your Slack User ID:**
- Open Slack → click your profile picture → **Profile**
- Click the **⋮** menu → **Copy member ID**

### Step 9: Run the Bot

```bash
python app.py
```

You should see:
```
2024-01-15 08:00:00 [INFO] app: Database ready.
2024-01-15 08:00:00 [INFO] app: All handlers registered.
2024-01-15 08:00:00 [INFO] schedulers.scheduler: Scheduler started.
2024-01-15 08:00:00 [INFO] app: Starting Slack bot in Socket Mode...
⚡️ Bolt app is running!
```

Open Slack, find the bot under **Apps**, and send it a message!

---

## 💬 Usage Examples

### Creating Tasks
```
remind me to study Rust at 7pm
submit Bitcoin application tomorrow at 5pm
finish portfolio next Friday at 3pm
call dentist next Monday at 10am
```

### Tasks Without a Date (Inbox)
```
learn open source
read the Rust book
watch that YouTube tutorial
```

### Listing Tasks
```
/today       → tasks due today
/upcoming    → next 7 days
/tasks       → all pending
/inbox       → inbox items
```

### Completing Tasks
```
done 3
complete 5
```

### Rescheduling
```
move 3 tomorrow 5pm
reschedule 2 next Friday 2pm
move 7 today 6:30pm
```

---

## 🚢 Deployment (Production)

### Option A: Run as a systemd Service (Linux VPS)

```bash
# Create the service file
sudo nano /etc/systemd/system/slack-assistant.service
```

```ini
[Unit]
Description=Personal Assistant Slack Bot
After=network.target

[Service]
Type=simple
User=youruser
WorkingDirectory=/home/youruser/slack-assistant
ExecStart=/home/youruser/slack-assistant/venv/bin/python app.py
Restart=always
RestartSec=10
EnvironmentFile=/home/youruser/slack-assistant/.env

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl daemon-reload
sudo systemctl enable slack-assistant
sudo systemctl start slack-assistant
sudo systemctl status slack-assistant

# View logs
journalctl -u slack-assistant -f
```

### Option B: Docker

```dockerfile
FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
CMD ["python", "app.py"]
```

```bash
docker build -t slack-assistant .
docker run -d --name slack-assistant \
  --env-file .env \
  -v $(pwd)/assistant.db:/app/assistant.db \
  slack-assistant
```

### Option C: Railway / Render / Fly.io

1. Push your code to GitHub (make sure `.env` is in `.gitignore`!)
2. Create a new project on Railway/Render
3. Set environment variables in the dashboard
4. Deploy — these platforms will run `python app.py` automatically

---

## 🔧 Configuration

All configuration is in `.env`:

| Variable | Default | Description |
|---|---|---|
| `SLACK_BOT_TOKEN` | required | `xoxb-...` token from OAuth page |
| `SLACK_APP_TOKEN` | required | `xapp-...` token from Socket Mode |
| `SLACK_USER_ID` | required | Your Slack user ID for broadcasts |
| `DATABASE_PATH` | `assistant.db` | SQLite file path |
| `TIMEZONE` | `UTC` | Your timezone (e.g. `America/New_York`) |
| `DAILY_AGENDA_TIME` | `08:00` | Morning agenda time (HH:MM UTC) |
| `WEEKLY_REVIEW_DAY` | `6` (Sunday) | 0=Mon, 6=Sun |
| `WEEKLY_REVIEW_TIME` | `19:00` | Weekly review time (HH:MM UTC) |

---

## 🐛 Troubleshooting

**Bot doesn't respond to messages:**
- Make sure `message.im` event is subscribed in Event Subscriptions
- Check the bot is in your DM channel (open the app in Slack)

**Slash commands don't work:**
- Verify slash commands are registered with the exact names in the Slack app settings
- Interactivity must be enabled even if Socket Mode is on

**Reminders not sending:**
- Check `SLACK_USER_ID` is set correctly in `.env`
- Look at `assistant.log` for errors

**"Missing required environment variables" error:**
- Run `cp .env.example .env` and fill in all values

---

## 🧩 Extending the Bot

The codebase is designed to be easy to extend:

- **Add a new command:** Add a handler in `handlers/command_handler.py`
- **Change reminder timing:** Edit `REMINDER_STAGES` in `services/reminder_service.py`
- **Add a new scheduled job:** Add a job in `schedulers/scheduler.py`
- **Change message formatting:** Edit `services/formatter.py`
- **Improve NLP parsing:** Edit `utils/nlp_parser.py`

---

## 📄 License

MIT — use it however you like!
