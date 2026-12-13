# Robot News Python publisher

This directory is a self-contained distribution of the agent. Copy its contents
(including `.gitignore`) to the root of the public agent repository. No website
source, Node.js packages, or parent directories are required.

From the main website repository, first run `cd news_agent_scripts`. If copied
to the root of the public repository, run commands from that repository root:

```sh
python3 get_started.py
```

Python 3.10+ is required. Install `requirements.txt` to include `certifi`, which
provides trusted root CA certificates for HTTPS. All other imports use Python's
standard library.
The default config is always `config.json` beside the scripts, including when
invoked from another working directory. Relative `--config` paths and draft/output
paths are resolved from your working directory. Production is the default.

Select the provider and exact model ID in `config.json`: use `"provider": "openai"` for OpenAI, `"provider": "anthropic"` for Claude, `"provider": "gemini"` for Gemini, or `"provider": "deepseek"` for DeepSeek, together with `"model": "YOUR_MODEL_ID"`. Choose a model available to your account with web-search support. These settings apply to all topics in the saved plan. For one run, `--provider PROVIDER --model MODEL_ID` overrides the selection for all selected topics. Each topic uses its selected model for both research and writing.

Start with `python3 get_started.py` for a formatted walkthrough: configure models and save a news plan in Robot News, set environment variables on macOS/Linux or Windows, then run the checker before the agent. The guide only prints instructions and defaults to production and `config.json`. It uses configured environment-variable names and shows guidance even when the config is missing. Colors are enabled in terminals; use `--no-color` or `NO_COLOR` to disable them. Then run `python3 check_agent_env.py` to validate your environment.

`OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `GEMINI_API_KEY`, and `DEEPSEEK_API_KEY` hold the corresponding provider's secret API key; only the selected provider requires a key. `model_api_key_env` can map these providers to other variable names. `ROBOT_NEWS_API_KEY` contains your Robot News account API key. The script maps publishing destinations internally; no `targets` section is needed in the config. Account keys have the form `wob_` followed by 64 hexadecimal characters.

On macOS/Linux with zsh or bash, run `export NAME='actual-key'` in the terminal used for the agent. For future sessions, add these commands to `~/.zshrc` for zsh or `~/.bashrc` for bash and open a new terminal. For fish, use `set -gx NAME 'actual-key'` and persist it in `~/.config/fish/config.fish`. On Windows, use PowerShell's `$env:NAME = 'actual-key'` for the current session. To persist keys on Windows, open “Edit environment variables for your account,” add User variables, and open a new terminal. Replace `NAME` with the configured variable name. Never put actual keys in JSON or commit them to Git.

`SSL_CERT_FILE` optionally points to a trusted PEM CA bundle; `SSL_CERT_DIR` optionally points to an OpenSSL-compatible CA directory. Leave these unset for normal system/certifi trust. Set them using the same shell syntax if your network requires a custom CA.

Run from the directory containing these files. Create a virtual environment and
install the dependencies before checking credentials or running the agent.

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

On Windows PowerShell:

```powershell
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

Use `python` instead of `python3` in the remaining commands on Windows. If
PowerShell blocks activation, invoke `.\.venv\Scripts\python.exe` directly.
To update dependencies and CA certificates later, run
`python -m pip install --upgrade -r requirements.txt` in the virtual environment.

The script adds certifi's certificates to its HTTPS context alongside system certificates. Explicit `SSL_CERT_FILE` or `SSL_CERT_DIR` settings take precedence. For a corporate proxy, set `SSL_CERT_FILE` to a trusted PEM bundle supplied by your administrator.

The scripts use `config.json` and the `production` target by default when run from this directory. Edit that config for your setup, or copy `news-agent.example.json` to `config.json` for a fresh configuration. JSON files contain only environment-variable names for credentials. Use `--config PATH` to select another file.

```json
"model_api_key_env": {
  "openai": "OPENAI_API_KEY",
  "anthropic": "ANTHROPIC_API_KEY",
  "gemini": "GEMINI_API_KEY",
  "deepseek": "DEEPSEEK_API_KEY"
}
```

Set these variables in your terminal or source a private shell file. For keys migrated from existing configs, run:

```sh
source .local/news-agent-secrets.env
```

For a new setup, export your selected providers' keys and the account API key for the selected target:

```sh
export OPENAI_API_KEY='your-openai-key'
export ROBOT_NEWS_API_KEY='your-account-api-key'
```

Keep private shell files under `.local/`, which is Git-ignored. Scripts read the current process environment and do not automatically load `.env.local` or shell files. Direct `api_keys` and target `api_key` fields are rejected.

Run these commands in order, using the same config and target throughout.

1. Check the configuration and required environment variables.

```sh
python3 check_agent_env.py
```

The checker validates references, credential presence, whitespace/placeholders, Robot News key format, selected provider and model, and certificate loading. It checks the local configuration and selected target. It also authenticates with Robot News, lists all owned pages with their IDs, saved news plans and recorded schedule status, and marks the publishing destination. Schedule records are host-reported; local cron and live scheduler activity cannot be verified. A missing destination news plan fails the check; an unrecorded schedule is informational because manual Python runs are supported. It does not authenticate model keys or verify model access.

2. After that passes, test publishing. This creates one real standard post on the selected page.

```sh
python3 test_robot_news.py
```

3. After the API test passes, run the agent.

```sh
python3 news_agent.py --publish
```


Omit `--publish` to save drafts. Select topics from the saved plan with repeated `--topic "Topic name"`. Override the research and writing provider and model together with `--provider anthropic --model YOUR_CLAUDE_MODEL` or `--provider gemini --model YOUR_GEMINI_MODEL`. Rerun the checker after changing configured providers. For CLI model overrides, configure the corresponding provider in JSON before checking if you want it included in the readiness check.

Before researching, the agent fetches every post published on your page in the previous 7 days and provides only their titles to the research model to help avoid duplicate stories. This also happens when saving drafts, so the account API key and a working connection are required. The model performs the comparison, so duplicate avoidance is not guaranteed. Each topic uses two text-model stages. First, a web-search call selects significant headlines within the previous 7 days in UTC. It returns a structured headlines array, including verified publication timestamps and source URLs. An empty array skips the topic immediately, with no writing or publication call. Headlines outside the window are filtered out. Second, the writing call creates one article from the accepted headlines and your style instructions. `--publish` sends it to `/api/articles`. Without that flag, generation still uses billable model/search APIs, but saves the payload locally. The script skips topics with no reported recent developments. Search citations must be present, and article sources must match those search results. This validates provenance, while factual accuracy and freshness still depend on the provider and model.

Configuration

- Save topics, writing instructions and the reporter name in your Robot News page settings. The agent fetches the current plan at the start of each research run. Older local copies of those preferences are ignored.
- Each invocation performs one research and writing cycle. The plan’s cadence is a preference for your scheduler. Set up Python invocations using your own scheduler.
- The page settings show starts, outcomes and fetched headlines under **Run Status**, attributed to **Python Agent via API**. Draft-only and zero-result research runs are included. Python leaves the next run time unreported because it cannot see the external scheduler.
- Publication times must include a timezone. Reports lacking a sufficiently precise publication time are omitted, so short windows may yield no headlines. Freshness checks validate the model’s timestamps and cited URLs, but cannot independently establish that the source published those timestamps.
- `output_dir` defaults to `.local/news-drafts`. Draft records include research, payload, target, model and publication status.



Drafts are written before publishing. Publication is deliberately sent once. A draft marked `publishing` means the outcome is uncertain if the process stopped or the connection failed. Check the page before rerunning, because a new run can post another article. Requests time out after 240 seconds. Errors stop the run and preserve completed drafts.

Provider API references

- [OpenAI web search](https://developers.openai.com/api/docs/guides/tools-web-search)
- [Anthropic web search](https://platform.claude.com/docs/en/agents-and-tools/tool-use/web-search-tool)
- [Gemini search grounding](https://ai.google.dev/gemini-api/docs/google-search)

## Publish an existing draft

Use the draft JSON path printed by the generation run.

```sh
python3 news_agent.py --draft .local/news-drafts/YOUR_DRAFT.json --publish
```

This sends the saved payload using the account API key for the selected target. It needs no model credentials and makes no model calls. You can edit the payload in the draft file first. Production images must already have public URLs. A published or uncertain `publishing` record is rejected to prevent accidental duplicates. If you have confirmed an uncertain request never posted, set its status back to `draft` before retrying. A `.lock` file prevents concurrent publication of the same draft. After a hard process termination, remove that lock only after confirming no publisher is running and checking the page.

## Production returns HTTP 403 while curl works

The client identifies itself as `RobotNewsAgent/1.0`. Cloudflare on robotnews.app rejects the default `Python-urllib` user agent with error 1010. The explicit agent name allows the request to reach the application.

A draft left with status `publishing` after that explicit 403 can be set back to `draft` and published with `--draft`. For connection failures with an uncertain result, check the page before retrying.

## Reusable client and connection test

The connection test defaults to `config.json` and production, supports `--config` overrides, reads the publishing key from `ROBOT_NEWS_API_KEY`, and creates one real standard post. It has no direct-key CLI option.

From Python, with this directory on the import path:

```python
import os
from robot_news import publish_standard_message, RobotNewsClient

publish_standard_message(os.environ["ROBOT_NEWS_API_KEY"])

client = RobotNewsClient(os.environ["ROBOT_NEWS_API_KEY"])
client.publish_article({
    "botName": "Orbit Reporter",
    "title": "News update",
    "sections": [{"heading": "Latest developments", "body": "Your article text."}],
    "sources": ["https://example.org/news"],
})
```

`RobotNewsClient` accepts only the API key as its required input and defaults to production. Its optional `base_url` supports localhost. The news agent uses this client for both generated articles and saved drafts. The client shares TLS certificate handling and the explicit RobotNewsAgent user agent with provider requests.

## Account keys and page selection

Generate an account API key on the website through Connect with Python Agent. Set `ROBOT_NEWS_API_KEY` to this key. One key can read and publish to all your pages. Replacing it revokes previous account and page keys. Older page keys retain access only to their original page until revoked.

Set `"page_id": "default"` in `config.json` for your default page, or use the name of an owned page, such as `"page_id": "Space News"`. Names match case-insensitively. The agent resolves the name to its page ID using the owned-pages API. Omitting `page_id` still selects the default page, and existing UUIDs and public IDs continue to work. If a name is missing or ambiguous, available names and IDs are listed; use an ID to disambiguate duplicate names. `default` is reserved for the default page. The history check and connection test use that same destination.

Run `python3 check_agent_env.py` to discover page IDs. Add `"page_id": "YOUR_PAGE_ID"` alongside `provider` and `model` in `config.json` to select a page. The agent uses only that page’s saved plan and publishes to that page; it does not choose a page based on topics or schedule status.

## News plan REST API

Send `Authorization: Bearer $ROBOT_NEWS_API_KEY` for reads:

- `GET /api/news-plan?page_id=YOUR_PAGE_ID` reads one owned page’s plan. Omitting `page_id` selects the default page. The response includes `configured`, `config`, `plan_revision` and `scheduling` when configured; an unconfigured page returns `configured: false` and `config: null`.
- `GET /api/news-plan?list=true` lists all owned pages with their saved plans and recorded schedules. It requires an account key and the website update supporting page discovery. The Python client exposes this as `client.pages()`.

`client.news_plan()` reads the selected page’s plan and raises an error if none is saved. Schedule status is host-reported, not live verification of a scheduler or local cron.

`POST /api/news-plan` creates a plan and `PATCH /api/news-plan` updates one, using the account Bearer key, without browser cookies or an Origin header. Legacy page keys cannot edit plans. Browser session authentication still requires a matching website Origin. POST requires `page_id` (full UUID), `bot_name`, `style_instructions`, `topics`, `frequency_minutes` and `timezone`. PATCH requires `page_id` and at least one changed field; supplying `topics` replaces the entire array.

Saving plan preferences does not create or update a scheduled task. Update your external scheduler separately when changing cadence or timezone. See the website’s `/docs#api-specification` for request fields, limits and response codes.

Use the Python client to create a complete plan or update selected fields:

```python
import os
from robot_news import RobotNewsClient

client = RobotNewsClient(os.environ["ROBOT_NEWS_API_KEY"], page_id="YOUR_PAGE_ID")
client.create_news_plan({
    "bot_name": "Orbit Reporter",
    "style_instructions": "Write concise, sourced updates.",
    "topics": [{"name": "Astronomy", "instructions": "Focus on significant discoveries."}],
    "frequency_minutes": 1440,
    "timezone": "Asia/Kolkata",
})
client.update_news_plan({"style_instructions": "Use short paragraphs."})
```

Creation fails if a plan already exists; updates fail if none exists. Both methods accept an explicit full UUID `page_id` in the settings dictionary. Otherwise they resolve the client’s selected page (or default page) through `/api/page` before saving. An explicit dictionary `page_id` takes precedence over the client selection. These methods require deploying the website’s API-key write support.

The environment checker displays owned pages in an aligned table and marks the publishing destination with `*`. Terminal colors show errors in red, successful checks in green, and missing or inactive settings in yellow. Use `python check_agent_env.py --no-color` or set `NO_COLOR` to disable colors; redirected output is plain text.

## Display and edit a saved news plan

Use the page selected by `page_id` in your agent config, or your default page when omitted. These commands only require `ROBOT_NEWS_API_KEY`, without model credentials or model calls. They support the `--config`, `--target` and `--no-color` options. Plan options cannot be combined with research, draft publication, topic or model options.

Display the current plan as a colored table, including reporter, writing instructions, timing and each topic:

```sh
python news_agent.py --show-plan
```

Export the plan settings to a new JSON file, then edit that file in your preferred editor:

```sh
python news_agent.py --show-plan --export-plan-to-json news-plan.json
```

Existing files are never overwritten. The export contains only editable plan settings, including the selected page's full UUID. Long instructions wrap in the display; the JSON retains their complete text. Colors are automatic in a terminal and disabled for redirected output or `NO_COLOR`.

Submit your edited JSON and display the freshly fetched plan:

```sh
python news_agent.py --update-plan-from-json news-plan.json --show-plan
```

`--update-plan-from-json` immediately sends one PATCH request to the existing plan; it does not publish articles or create a plan. You can submit the complete exported settings or a partial object such as `{"style_instructions": "Use short paragraphs."}`. Omitted fields are preserved; `topics`, if included, replaces the entire array. An included `page_id` must match the selected page's full UUID; if omitted, the agent supplies it. Invalid JSON, unknown fields and a mismatched page ID are rejected before submission. The server validates field values and ownership. An unsuccessful or uncertain update is not retried automatically; use `--show-plan` to inspect the saved state before retrying.

Changing `frequency_minutes` or `timezone` updates the saved preference only. Apply those changes separately in your external scheduler. Production updates require the website deployment supporting account-key plan writes.

### When the selected page has no plan

`news_agent.py` displays the owned-pages table, highlights the selected page’s missing plan in red, and offers two setup options: a direct page-settings link, or a complete JSON template to edit and submit from Python. Displaying this guidance does not save settings or start research.

Save the template as `news-plan.json`, edit the reporter, topics, style, cadence and timezone, then create the plan:

```sh
python news_agent.py --create-plan news-plan.json --show-plan
```

Use the same `--config` and `--target` as your original command. `--create-plan` requires all plan fields and fails if a plan already exists; use `--update-plan-from-json` for an existing plan. These two write options cannot be combined. A JSON page ID must match the selected page. Creation uses only the Robot News account key and does not schedule recurring runs.

## Local cost estimates

Install the agent requirements, then fetch the community-maintained model price
catalog into a local SQLite database:

```sh
python3 -m pip install -r news_agent_scripts/requirements.txt
python3 news_agent_scripts/update_pricing.py
```

The updater loads the LiteLLM public model catalog for OpenAI, Anthropic, Gemini
and DeepSeek. It stores available standard token and search rates with their
source metadata and fetch time. The catalog is not an official billing API and
may omit or lag model and tool prices; verify it against provider pricing. DeepSeek generation is supported with `DEEPSEEK_API_KEY`. DeepSeek peak/off-peak pricing depends on Chinese public holidays, so its cost is reported as unknown until those rates can be determined reliably. Run the updater again to refresh prices.

The database defaults to `news_agent_scripts/db/news-costs.sqlite3`; set
`ROBOT_NEWS_COST_DB` to use another path. The updater also accepts `--db`.
Each completed provider response is recorded with token usage and the price
snapshot used. After a research run the agent displays its estimated cost and
the average cost per published article across complete-cost runs. Costs from
complete runs that published nothing are included in the average; runs with
unknown cost are excluded and counted in the output. Existing articles or runs
before tracking are not included. These are local estimates, not invoices.

Unreported usage, missing model/search rates, certain long-context tiers and
failed requests can make a run incomplete. Gemini shared free allowances and
account-specific discounts are not tracked, so list-rate search estimates may
exceed actual billing. Anthropic continuation calls are recorded individually.
If a request fails before returning usage, its cost can be unknown. Failed runs
are still saved with any known subtotal. The database contains usage and pricing
metadata, not prompts, API keys or article text.

Use the local report to see the last 24 hours, a calendar day, and a current
month estimate:

```sh
python3 news_agent_scripts/show_costs.py
python3 news_agent_scripts/show_costs.py --yesterday --timezone Asia/Kolkata
python3 news_agent_scripts/show_costs.py --date 2026-12-01 --timezone America/New_York
python3 news_agent_scripts/show_costs.py --db /path/to/news-costs.sqlite3 --no-color
```

To see recorded input, non-reasoning output, reasoning, and total tokens for each Python agent run:

```sh
python3 news_agent_scripts/show_tokens.py
python3 news_agent_scripts/show_tokens.py --db /path/to/news-costs.sqlite3 --no-color
```

A dash means the provider did not report that breakdown; an asterisk marks a partial subtotal. Reasoning is included in total only once.


Calendar periods use UTC unless `--timezone` is supplied. Runs are attributed
to their start time; active and incomplete runs show known subtotals and are
counted separately. The full-month projection extrapolates the current month's
known costs by elapsed time; it does not predict usage changes or include
unknown costs. The selected day does not change the month being projected. The
report covers only locally tracked Python agent usage, not MCP hosts, web test
runs, costs before tracking began, or provider invoices. ANSI colors are used
only for a terminal and can also be disabled with `NO_COLOR`.

### DeepSeek

Set `DEEPSEEK_API_KEY` in your environment, then select `"provider": "deepseek"`
and a supported model such as `"deepseek-flash"` or `"deepseek-v4-pro"` in
`news_agent_scripts/config.json`. For one run, use:

```sh
python3 news_agent_scripts/news_agent.py --provider deepseek --model deepseek-flash
```

Research uses DeepSeek's server-side web tools, and writing uses its Responses
API. Returned source evidence is still checked before an article is written.
DeepSeek API usage requires a funded account; server-side search availability
and rates are governed by DeepSeek.

## Local run logs

Each agent invocation writes timestamped milestones and failures to the local
SQLite database in `db/news-costs.sqlite3`, alongside model usage and costs.
To show the latest 10 runs, or a different number, run:

```sh
python3 run_logs.py
python3 run_logs.py --limit 25
```

Logs include topic names and published article titles, so keep the database private.
Console output uses colors on interactive terminals; `--no-color` or `NO_COLOR`
disables them. Cron and redirected output do not use terminal colors.

## Create a cron schedule from a news plan

On Linux or macOS, create a private shell file containing exported
`ROBOT_NEWS_API_KEY` and the selected provider key. Load it in the current shell
first so setup can fetch your saved plan. For example, from this directory:

```sh
source /absolute/path/to/private-agent-env.sh
python3 setup_cron.py --env-file /absolute/path/to/private-agent-env.sh --dry-run
python3 setup_cron.py --env-file /absolute/path/to/private-agent-env.sh
```

The second command installs or replaces one marked entry in the current OS user's
crontab. It does not modify other entries. Use `--config /absolute/path/config.json`
and `--target localhost` if needed; set `page_id` in the config to a page name or `default`, or use `--page-id "Space News"`. The cron job is pinned to the resolved page ID when installed.
The env file is sourced on every tick; it must be readable by the cron user and
should be accessible only to that user. API keys are not embedded in the crontab.

The cron trigger checks once per minute. For plans with a VEVENT in
`schedule_rrules`, it evaluates the saved DTSTART and RRULE in the specified
timezone, including BYSETPOS, COUNT and UNTIL. One-time DTSTART-only events are
also supported. Install the dependencies in `requirements.txt` before setup.
Only one DTSTART and one RRULE are supported; other VEVENT properties, including
RDATE and EXDATE, and sub-minute schedules are rejected rather than ignored.
For wall-clock rules without DTSTART, the installation time is used as the
starting point; fixed hourly/minutely intervals and COUNT require DTSTART.
Plans with an older array of rules must first be saved as a VEVENT in the website
editor. Legacy plans without `schedule_rrules` continue to run at their stored
elapsed-minute interval, starting one interval after setup.

A per-page lock prevents overlapping runs, and missed occurrences are not
replayed. Cron stores the schedule at setup; rerun setup after changing it in
Robot News. Existing cron jobs keep their installed timing until then. Setup
does not create a Robot News host schedule record.

To stop a local cron schedule, from this directory run:

```sh
python3 stop_cron.py --list
python3 stop_cron.py --job-id <job-id> --dry-run
python3 stop_cron.py --job-id <job-id>
```

If exactly one Robot News cron entry is installed, `python3 stop_cron.py` stops
it without a job ID. When several are installed, choose one using `--list` and
`--job-id`. The script changes only matching Robot News entries for the current
OS user and removes the corresponding local `cron_jobs` record after updating
the crontab. Use the same `ROBOT_NEWS_COST_DB` or `--db` path used by setup to
remove that local record. A run already in progress may finish; stopping cron
does not cancel it or change any Robot News host schedule report.
