Discord : https://discord.gg/CJ39yVvhv

NOTE : **Version 0.1.0 was Deleted, Here Is V.0.2.0.**
<div align="center">

# AI Failover Gateway

**Use 20+ AI APIs as one. When a key hits its limit, the next one takes over automatically.**

**A UOBI TECHNOLOGY project** · Developed by **Ubaid ur Rehman** · MIT License

</div>

---

## What is this?

**AI Failover Gateway** by **UOBI TECHNOLOGY** puts many AI providers (Groq, Gemini, OpenAI, Claude, Mistral, DeepSeek, OpenRouter, ... **26 pre-configured**) behind **one single interface**.

You send a request. The gateway tries your first provider. If its quota is finished, the key is rate-limited, or the provider is down, it **instantly retries on the next provider** — your app never sees the error.

```
 your app ──► AI Failover Gateway ──► 1. Groq        ✗ rate limit  ──┐
                                      2. Cerebras    ✗ quota over  ──┤  automatic
                                      3. Gemini      ✓ answers!  ◄───┘  failover
                                      ...
                                      26. Anthropic  (never reached)
```

## Features

- ✅ **26 providers pre-configured** — add as many as you like, there is no limit
- ✅ **Automatic failover** on rate limits, exhausted quota, bad keys, server errors and timeouts
- ✅ **Multiple keys per provider** (`KEY1,KEY2,KEY3`) — each key is its own failover slot
- ✅ **Smart cooldowns** — a failed key is skipped for a while, then retried automatically
- ✅ **3 ways to use it:** terminal chat, Python library, or a local OpenAI-compatible server
- ✅ **Self-diagnosis:** `check` tests every key, `models` lists the models your key can use
- ✅ **Zero dependencies** — pure Python 3.9+, works on Android (Termux), Windows, Ubuntu/Debian, Fedora, Arch, macOS, Docker and more
- ✅ Two strategies: `failover` (priority order) or `round_robin` (spread the load)

## Supported providers

You only need keys for the providers you want to use. Providers without a key are skipped automatically.
Providers are tried **top to bottom** (free/fast ones first, paid ones last) — reorder them in `config.json`.

| # | Provider | Env variable | Default model | Get a key |
|---|----------|--------------|---------------|-----------|
| 1 | groq ⭐ | `GROQ_API_KEYS` | `openai/gpt-oss-120b` | console.groq.com |
| 2 | cerebras ⭐ | `CEREBRAS_API_KEYS` | `gpt-oss-120b` | cloud.cerebras.ai |
| 3 | sambanova ⭐ | `SAMBANOVA_API_KEYS` | `gpt-oss-120b` | cloud.sambanova.ai |
| 4 | gemini ⭐ | `GEMINI_API_KEYS` | `gemini-flash-latest` | aistudio.google.com |
| 5 | openrouter ⭐ | `OPENROUTER_API_KEYS` | `openai/gpt-oss-20b:free` | openrouter.ai/keys |
| 6 | github ⭐ | `GITHUB_MODELS_API_KEYS` | `openai/gpt-4o-mini` | github.com/settings/tokens |
| 7 | huggingface ⭐ | `HUGGINGFACE_API_KEYS` | `openai/gpt-oss-120b` | huggingface.co/settings/tokens |
| 8 | nvidia ⭐ | `NVIDIA_API_KEYS` | `meta/llama-3.3-70b-instruct` | build.nvidia.com |
| 9 | siliconflow ⭐ | `SILICONFLOW_API_KEYS` | `Qwen/Qwen3-8B` | cloud.siliconflow.com |
| 10 | zhipu ⭐ | `ZHIPU_API_KEYS` | `glm-4.5-flash` | z.ai/manage-apikey/apikey-list |
| 11 | mistral ⭐ | `MISTRAL_API_KEYS` | `mistral-small-latest` | console.mistral.ai |
| 12 | together | `TOGETHER_API_KEYS` | `openai/gpt-oss-120b` | api.together.ai |
| 13 | fireworks | `FIREWORKS_API_KEYS` | `accounts/fireworks/models/gpt-oss-120b` | fireworks.ai |
| 14 | deepinfra | `DEEPINFRA_API_KEYS` | `meta-llama/Llama-3.3-70B-Instruct` | deepinfra.com |
| 15 | hyperbolic | `HYPERBOLIC_API_KEYS` | `meta-llama/Llama-3.3-70B-Instruct` | app.hyperbolic.xyz |
| 16 | novita | `NOVITA_API_KEYS` | `meta-llama/llama-3.3-70b-instruct` | novita.ai |
| 17 | nebius | `NEBIUS_API_KEYS` | `meta-llama/Llama-3.3-70B-Instruct` | tokenfactory.nebius.com |
| 18 | moonshot | `MOONSHOT_API_KEYS` | `kimi-k2-0905-preview` | platform.moonshot.ai |
| 19 | dashscope | `DASHSCOPE_API_KEYS` | `qwen-plus` | modelstudio.console.alibabacloud.com |
| 20 | deepseek | `DEEPSEEK_API_KEYS` | `deepseek-chat` | platform.deepseek.com |
| 21 | cohere ⭐ | `COHERE_API_KEYS` | `command-a-03-2025` | dashboard.cohere.com |
| 22 | perplexity | `PERPLEXITY_API_KEYS` | `sonar` | perplexity.ai/settings/api |
| 23 | xai | `XAI_API_KEYS` | `grok-4` | console.x.ai |
| 24 | ai21 | `AI21_API_KEYS` | `jamba-large` | studio.ai21.com |
| 25 | openai | `OPENAI_API_KEYS` | `gpt-5-mini` | platform.openai.com/api-keys |
| 26 | anthropic (native API) | `ANTHROPIC_API_KEYS` | `claude-haiku-5-5` | console.anthropic.com |

⭐ = has a free tier. *Free tiers, limits and model names change often — always check the provider's website.*

Any other OpenAI-compatible API can be added in 5 lines (see [Add another provider](#add-another-provider)).

---

## Setup (step by step)

**Requirements:** Python 3.9+ and git. No other packages needed (zero dependencies).

> 🚀 **Fastest way:** clone the repo, then run the installer for your system (it installs Python/git if missing and creates `.env`):
> - Linux / Termux / macOS / WSL: `bash install.sh`
> - Windows: `powershell -ExecutionPolicy Bypass -File .\install.ps1`
> - Any OS with Docker: see [Docker](#docker-any-os)


| Your system | Jump to |
|---|---|
| Android | [Termux](#android-termux) |
| Windows 10/11 | [Windows](#windows-1011) |
| Ubuntu / Debian / Mint / Kali / WSL | [Ubuntu & Debian](#ubuntu--debian--mint--kali--wsl) |
| Fedora / RHEL / CentOS | [Fedora](#fedora--rhel--centos) |
| Arch / Manjaro | [Arch](#arch--manjaro) |
| openSUSE / Alpine | [Other Linux](#opensuse--alpine) |
| macOS | [macOS](#macos) |
| iPhone / iPad | [iOS](#ios-ish-ish--a-shell) |
| Any OS | [Docker](#docker-any-os) |

### Android (Termux)

Install Termux from **F-Droid** (the Play Store version is outdated), then:

```bash
pkg update -y && pkg install -y python git nano
git clone https://github.com/Uobitechnology/ai-failover-gateway.git
cd ai-failover-gateway
cp .env.example .env
nano .env
python -m ai_failover check
```

> In `nano`: paste your keys, press **CTRL + X**, then **Y**, then **Enter** to save.
> Keep the project in Termux's home folder (`~`), not on the sdcard.
> Keep it running in the background: `termux-wake-lock` (or use `tmux`: `pkg install tmux`).

### Windows 10/11

1. Install Python from [python.org](https://www.python.org/downloads/) — **tick "Add Python to PATH"** — and Git from [git-scm.com](https://git-scm.com/download/win). Or with winget:
   ```powershell
   winget install -e --id Python.Python.3.12
   winget install -e --id Git.Git
   ```
2. Open a **new** PowerShell window:
   ```powershell
   git clone https://github.com/Uobitechnology/ai-failover-gateway.git
   cd ai-failover-gateway
   copy .env.example .env
   notepad .env
   python -m ai_failover check
   ```
   If `python` is not found, use `py -m ai_failover check`.

### Ubuntu / Debian / Mint / Kali / WSL

```bash
sudo apt update && sudo apt install -y python3 python3-pip git nano
git clone https://github.com/Uobitechnology/ai-failover-gateway.git
cd ai-failover-gateway
cp .env.example .env
nano .env
python3 -m ai_failover check
```

### Fedora / RHEL / CentOS

```bash
sudo dnf install -y python3 python3-pip git nano
git clone https://github.com/Uobitechnology/ai-failover-gateway.git
cd ai-failover-gateway && cp .env.example .env && nano .env
python3 -m ai_failover check
```

### Arch / Manjaro

```bash
sudo pacman -Sy --noconfirm python python-pip git nano
git clone https://github.com/Uobitechnology/ai-failover-gateway.git
cd ai-failover-gateway && cp .env.example .env && nano .env
python -m ai_failover check
```

### openSUSE / Alpine

```bash
# openSUSE
sudo zypper install -y python3 python3-pip git nano
# Alpine
sudo apk add python3 py3-pip git nano

git clone https://github.com/Uobitechnology/ai-failover-gateway.git
cd ai-failover-gateway && cp .env.example .env && nano .env
python3 -m ai_failover check
```

### macOS

```bash
# install Homebrew first if you don't have it: https://brew.sh
brew install python git
git clone https://github.com/Uobitechnology/ai-failover-gateway.git
cd ai-failover-gateway
cp .env.example .env
nano .env
python3 -m ai_failover check
```

### iOS (iSH / a-Shell)

Use **iSH** (Alpine Linux) or **a-Shell** from the App Store and follow the [Alpine](#opensuse--alpine) steps.

### Docker (any OS)

Works the same on Windows, macOS and Linux — only Docker is needed.

```bash
git clone https://github.com/Uobitechnology/ai-failover-gateway.git
cd ai-failover-gateway
cp .env.example .env        # Windows: copy .env.example .env
# add your keys to .env, then:
docker compose up -d --build
```

The server is now at `http://localhost:8000/v1`. Stop it with `docker compose down`. Check logs with `docker compose logs -f`.

### Install as a command (optional)

```bash
pip install .
ai-failover chat      # now works from anywhere
```

> **Run it forever (Linux):** `nohup python3 -m ai_failover > gateway.log 2>&1 &` — or use `tmux` / a systemd service.

### Add your API keys

Open `.env` and fill **only the providers you have**. No quotes, no spaces around `=`:

```env
GROQ_API_KEYS=gsk_abc123
GEMINI_API_KEYS=AIzaSyXYZ
OPENAI_API_KEYS=sk-key1,sk-key2,sk-key3     # several keys for one provider
MISTRAL_API_KEYS=
```

### Verify that everything works

```bash
python -m ai_failover check
```

Sample output:

```text
==================================================
  AI Failover Gateway  v0.2.0
  Use many AI APIs as one - automatic failover
  UOBI TECHNOLOGY | Dev by Ubaid ur Rehman
==================================================
Testing 4 provider slot(s)...

  [OK]   groq           openai/gpt-oss-120b                      412 ms  "OK"
  [OK]   gemini         gemini-flash-latest                      903 ms  "OK"
  [FAIL] mistral        mistral-small-latest                   auth: HTTP 401: {"error": {"message": "Invalid API Key"}}
  [FAIL] openai         gpt-4o-mini                            not_found: HTTP 404: model not found
         model not found. Some available models: gpt-5-mini, gpt-5
         full list: python -m ai_failover models openai

2/4 working.
```

If a provider says `not_found`, its default model name is outdated. Pick a current one:

```bash
python -m ai_failover models openai            # list all models for your key
python -m ai_failover models openrouter free   # list only models containing "free"
```

then put the name in `config.json` as `"model"` for that provider.

---

## How to use it

### 1. Terminal chat

```bash
python -m ai_failover chat        # or:  python chat.py
```

**Input / output:**

```text
==================================================
  AI Failover Gateway  v0.2.0
  Use many AI APIs as one - automatic failover
  UOBI TECHNOLOGY | Dev by Ubaid ur Rehman
==================================================
Providers loaded: groq, gemini, openai
Type a message and press Enter.   Commands: /new  /status  /exit

You: What is the capital of France?

AI [groq | openai/gpt-oss-120b]:
The capital of France is Paris.

You: And its population?

  [failover] groq failed (rate_limit) -> cooldown 60s

AI [gemini | gemini-3.5-flash]:
Paris has about 2.1 million people in the city proper, and roughly 12 million in the metro area.

You: /status
  groq           cooling down 58s       ok=1 failed=1
  gemini         ready                  ok=1 failed=0
  openai         ready                  ok=0 failed=0
```

Every answer shows **which AI answered** (`[provider | model]`). The `[failover]` line shows an automatic switch.

### 2. Python library

```python
from ai_failover import Router

router = Router.from_config("config.json")

# Input
print(router.ask("Explain recursion", system="Answer in exactly 2 short sentences."))

# Full chat (OpenAI format)
reply = router.chat([{"role": "user", "content": "Give me 3 startup ideas."}])
print(reply["choices"][0]["message"]["content"])
print("Answered by:", reply["provider"], "| model:", reply["model"])
```

```text
# Output
Recursion is when a function calls itself to solve a smaller version of the same problem. It stops when it reaches a simple base case.

1. A meal-planning app that uses what is already in your fridge ...
Answered by: cerebras | model: gpt-oss-120b
```

Run the full demo with `python example.py`.

### 3. Local server (works with any OpenAI-compatible app)

```bash
python -m ai_failover              # starts on http://127.0.0.1:8000
```

**Input:**

```bash
curl http://localhost:8000/v1/chat/completions \
  -H "Content-Type: application/json" \
  -d '{"messages":[{"role":"user","content":"Say hello in 3 languages"}]}'
```

**Output:**

```json
{
  "id": "chatcmpl-8f2c1b...",
  "object": "chat.completion",
  "model": "openai/gpt-oss-120b",
  "choices": [{"index": 0, "message": {"role": "assistant",
               "content": "Hello! Hola! Bonjour!"}, "finish_reason": "stop"}],
  "usage": {"prompt_tokens": 12, "completion_tokens": 9, "total_tokens": 21},
  "provider": "groq"
}
```

Use it from the official OpenAI SDK — just change the `base_url`:

```python
from openai import OpenAI

client = OpenAI(base_url="http://localhost:8000/v1", api_key="anything")  # or your GATEWAY_API_KEY
r = client.chat.completions.create(model="auto", messages=[{"role": "user", "content": "Hi"}])
print(r.choices[0].message.content)
```

Other endpoints: `GET /status` (health of every provider), `GET /health`, `GET /v1/models`.
Set `GATEWAY_API_KEY` in `.env` to require a password. Use `--host 0.0.0.0` to allow other devices on your network.

---

## Test the failover yourself

Put a **fake key first** and your real key second, in `.env`:

```env
GROQ_API_KEYS=fake-key-123,gsk_your_real_key
```

Run `python -m ai_failover chat` and ask anything. You will see:

```text
  [failover] groq#1 failed (auth) -> cooldown 3600s

AI [groq#2 | openai/gpt-oss-120b]:
...your answer...
```

The broken key was skipped and the next one answered. Works the same across different providers.

---

## CLI reference

| Command | What it does |
|---|---|
| `python -m ai_failover` | Start the local server (default) |
| `python -m ai_failover chat` | Interactive terminal chat |
| `python -m ai_failover check` | Test every key / model and report problems |
| `python -m ai_failover models <provider> [filter]` | List the models a provider offers for your key |
| `--config path.json` | Use a different config file |
| `--host 0.0.0.0 --port 9000` | Server address and port |

## How failover works

| Error from provider | Meaning | What the gateway does |
|---|---|---|
| 429 rate limit | too many requests per minute | skip that key for 60 s (or the `Retry-After` time) |
| 429 / 402 "quota / credits" | key exhausted | skip for 15 min |
| 401 / 403 | wrong or expired key | skip for 1 hour |
| 404 | model name retired / wrong | skip for 1 hour (fix the model in `config.json`) |
| 5xx, timeout, network | provider is down | skip for 30 s |
| 400 | request itself is wrong | try the next provider, no cooldown |

- If **all** providers are cooling down, the one that recovers first is still tried.
- If everything fails you get `AllProvidersFailed` (HTTP 503 from the server) with the reason for each provider.
- Some newer models reject `max_tokens` or `temperature`; the gateway automatically adapts the request and retries.

## Configuration (`config.json`)

```json
{
  "strategy": "failover",
  "timeout": 60,
  "cooldowns": { "rate_limit": 60, "quota": 900, "auth": 3600, "not_found": 3600, "server": 30 },
  "providers": [ ... ]
}
```

| Field | Meaning |
|---|---|
| `strategy` | `failover` = always try providers in order · `round_robin` = rotate to spread the load |
| `timeout` | seconds to wait for a provider before failing over |
| `cooldowns` | seconds to skip a provider after each kind of error |
| `providers` | ordered list; the **first** one is used first |

### Add another provider

Copy a block in `config.json` and add its key to `.env`:

```json
{
  "name": "myprovider",
  "type": "openai",
  "base_url": "https://api.example.com/v1",
  "api_keys_env": "MYPROVIDER_API_KEYS",
  "model": "model-name"
}
```

- `type` is `"openai"` for any OpenAI-compatible API, or `"anthropic"` for the native Claude API.
- Local models (Ollama, LM Studio): use `"base_url": "http://localhost:11434/v1"` and put any dummy text as the key.
- To disable a provider without deleting it, add `"enabled": false`.

## Troubleshooting

| Problem | Fix |
|---|---|
| `No providers loaded` | `.env` is missing or empty. Run `cp .env.example .env`, add a key, and run from the project folder. |
| `not_found` / HTTP 404 | Outdated model name. Run `python -m ai_failover models <provider>` and update `config.json`. |
| `auth` / HTTP 401 | Wrong or expired key. Create a new one on the provider's site. |
| `server` / HTTP 503 "high demand" | The provider is busy. Temporary — the gateway moves on to the next one. |
| `rate_limit` / HTTP 429 | Free-tier limit reached. Add more keys or more providers. |
| `Cannot find config.json` | Run the command from inside the project folder. |

## Limitations

- Streaming is simulated (the full answer arrives as one chunk)
- Text chat only — no tool/function calling or image input yet
- Cooldown state is kept in memory (it resets when the program restarts)

Pull requests are welcome.

## Tests

```bash
python -m unittest discover -s tests -v
```

## Publish your copy on GitHub

```bash
git init -b main
git add .
git status            # make sure .env is NOT listed (only .env.example)
git commit -m "AI Failover Gateway"
git remote add origin https://github.com/Uobitechnology/ai-failover-gateway.git
git push -u origin main
```

When asked for a password, paste a **Personal Access Token** (GitHub → Settings → Developer settings → Personal access tokens, scope `repo`).
**Never upload your real `.env` file** — it contains your API keys. It is already listed in `.gitignore`.

## License

MIT License — Copyright (c) 2026 **UOBI TECHNOLOGY** (Ubaid ur Rehman). See [LICENSE](LICENSE).
