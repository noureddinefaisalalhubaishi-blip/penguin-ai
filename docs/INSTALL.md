# Installing and running PENGUIN AI

Verified in this environment (Debian 12, Python 3.11.2) with the commands quoted.

## Requirements

- Python 3.11 or newer
- `pip` (this image needed `python3 get-pip.py --user --break-system-packages`
  because the distribution ships no pip; a normal machine will not)
- No GPU, no AI API key and no account are needed to start the server. A model
  is only needed from Phase 2 onward.

## Install

```bash
git clone https://github.com/noureddinefaisalalhubaishi-blip/penguin-ai.git
cd penguin-ai
python3 -m pip install -e ".[dev]"
```

If the environment is Debian-style and refuses user installs, add
`--user --break-system-packages`; on a normal machine or inside a virtualenv,
plain `python3 -m pip install -e ".[dev]"` is enough.

## Run

```bash
penguin                      # or: python3 -m penguin.cli
penguin --port 9000          # another port
```

It prints the data directory, the token **file** (never the token itself) and the
address. Defaults: `http://127.0.0.1:8412`, data in `~/.penguin`.

## Check it

```bash
curl -s http://127.0.0.1:8412/api/v1/health
# {"status":"ok","service":"penguin-ai","version":"0.1.0","time":"..."}

TOKEN=$(cat ~/.penguin/api_token)
curl -s -H "Authorization: Bearer $TOKEN" http://127.0.0.1:8412/api/v1/settings
```

Any request without the token, or with the wrong one, is answered `401` with
`{"error":"Missing or invalid API token."}`.

## Tests

```bash
python3 -m pytest
# 11 passed
```

## Configuration

Nothing is required. To change a default, set the environment variables in
`.env.example`: `PENGUIN_HOME`, `PENGUIN_HOST`, `PENGUIN_PORT`,
`PENGUIN_LOG_LEVEL`, `PENGUIN_API_TOKEN`.

The API token is generated once at `$PENGUIN_HOME/api_token` with permissions
`0600` and reused across restarts. Treat that file as the password to the local
API, and never commit it: `PENGUIN_HOME` lives outside the repository.

## What Phase 1 does not include yet

No chat, no model, no tools. Those are Phase 2 and Phase 5, and this document
will grow with them rather than describing them early.
