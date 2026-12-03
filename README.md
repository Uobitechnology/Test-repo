<div align="center">

# AI Failover Gateway

**Use 20+ AI APIs as one. When a key hits its limit, the next one takes over automatically.**

**A UOBI TECHNOLOGY project** · Developed by **Ubaid ur Rehman** · Commercial License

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
- ✅ **Real streaming** — tokens arrive live; if a provider fails *before* its first token, the next one takes over invisibly
- ✅ **Tool / function calling** — `tools` and `tool_choice` work on every provider, also on the native Claude API (converted automatically)
- ✅ **3 ways to use it:** terminal chat, Python library, or a local OpenAI-compatible server
- ✅ **Self-diagnosis:** `check` tests every key, `models` lists the models your key can use
- ✅ **Zero dependencies** — pure Python 3.9+, works on Android (Termux), Windows, macOS, Linux
- ✅ Two strategies: `failover` (priority order) or `round_robin` (spread the load)

## Live dashboard

Start the server and open **http://localhost:8000/dashboard** in any browser. It shows every provider, whether it is ready or cooling down, how many answers it gave and the last error — refreshed every 3 seconds. If you set `GATEWAY_API_KEY`, the page asks for it.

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

You need **Python 3.9 or newer**. Unzip the package you received (`git` is only needed if you were invited to a private repository instead).

### Android (Termux)

Install Termux from **F-Droid** (the Play Store version is outdated), then:

```bash
pkg update -y && pkg install -y python unzip nano
unzip ai-failover-gateway-*.zip
cd ai-failover-gateway
cp .env.example .env
nano .env
python -m ai_failover check
```

> In `nano`: paste your keys, then press **CTRL + X**, then **Y**, then **Enter** to save.
> Keep the project in Termux's home folder (`~`), not on the sdcard.

### Windows (PowerShell)

```powershell
Expand-Archive -Path .\ai-failover-gateway-*.zip -DestinationPath .
cd ai-failover-gateway
copy .env.example .env
notepad .env
python -m ai_failover check
```

### macOS / Linux

```bash
unzip ai-failover-gateway-*.zip
cd ai-failover-gateway
cp .env.example .env
nano .env
python3 -m ai_failover check
```

*(Invited to a private GitHub repository instead of getting a zip? Use `git clone <the repository URL you were given>` and continue from `cd ai-failover-gateway`.)*

*(Optional)* install it as a command: `pip install .` — then you can type `ai-failover chat` from anywhere.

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
  AI Failover Gateway  v0.4.0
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
  AI Failover Gateway  v0.4.0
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

AI [gemini | gemini-flash-latest]:
Paris has about 2.1 million people in the city proper, and roughly 12 million in the metro area.

You: /status
  groq           cooling down 58s       ok=1 failed=1
  gemini         ready                  ok=1 failed=0
  openai         ready                  ok=0 failed=0
```

Answers appear **live, word by word**. Every answer shows **which AI answered** (`[provider | model]`). The `[failover]` line shows an automatic switch.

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

**Streaming** — print the answer while it is being written:

```python
for chunk in router.chat_stream([{"role": "user", "content": "Tell me a short story about a robot."}]):
    if chunk["choices"]:
        print(chunk["choices"][0]["delta"].get("content") or "", end="", flush=True)
```

**Tool / function calling** — same format as the OpenAI API:

```python
tools = [{"type": "function", "function": {
    "name": "get_weather", "description": "Current weather for a city",
    "parameters": {"type": "object", "properties": {"city": {"type": "string"}}, "required": ["city"]}}}]

reply = router.chat([{"role": "user", "content": "What is the weather in Paris?"}], tools=tools)
message = reply["choices"][0]["message"]
for call in message.get("tool_calls") or []:
    print(call["function"]["name"], call["function"]["arguments"])   # get_weather {"city": "Paris"}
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

Streaming and tools work through the server too (`"stream": true`, `"tools": [...]`). With the OpenAI SDK:

```python
stream = client.chat.completions.create(model="auto", stream=True,
                                        messages=[{"role": "user", "content": "Count to 5"}])
for part in stream:
    if part.choices:
        print(part.choices[0].delta.content or "", end="")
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
- **Streaming:** failover works until the first token arrives (errors, rate limits, empty answers). If a provider dies *after* it started answering, that answer cannot be moved to another provider: the stream ends with an `error` event and the provider is put on cooldown, so the next request goes elsewhere.
- **Tool calling:** `tools`, `tool_choice` and `parallel_tool_calls` are forwarded as they are. The native Claude adapter converts tool definitions, tool calls and tool results automatically. A provider or model without tool support answers with HTTP 400, so the gateway simply tries the next one.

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

- A streamed answer that has already started cannot be continued on another provider (see *How failover works*)
- Not every provider or model supports tool calling; the gateway forwards the request unchanged
- Image input is passed unchanged to OpenAI-compatible providers, but is not converted for the native Claude adapter
- Cooldown state is kept in memory (it resets when the program restarts)

Found a bug or need a feature? Open an issue or contact **UOBI TECHNOLOGY** (see License & Support below).

## Tests

```bash
python -m unittest discover -s tests -v
```

## License & Support

This is **commercial software** — Copyright (c) 2026 **UOBI TECHNOLOGY** (Ubaid ur Rehman). All rights reserved. See [LICENSE](LICENSE).

| You get | Details |
|---|---|
| Full source code | Use it and modify it for your own projects and business |
| Not allowed | Reselling, giving away, or publishing the source publicly |
| Support | Setup help, custom providers and custom features on request |

Licensing, custom work and permission requests: **https://github.com/Uobitechnology**
