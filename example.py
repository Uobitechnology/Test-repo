"""Use the gateway as a Python library.  Run:  python example.py"""
from ai_failover import Router, AllProvidersFailed

router = Router.from_config("config.json")

# 1) Simplest: ask a question, get text back
print(router.ask("What is the capital of France? Answer in one short sentence."))

# 2) With a system prompt and options
print(router.ask("Explain recursion", system="Answer in exactly 2 short sentences.", max_tokens=200))

# 3) Full chat (OpenAI format) - also tells you WHICH AI answered
reply = router.chat([
    {"role": "system", "content": "You are a helpful assistant."},
    {"role": "user", "content": "Give me 3 startup ideas."},
])
print(reply["choices"][0]["message"]["content"])
print("Answered by:", reply["provider"], "| model:", reply["model"])

# 4) Health of every provider
for s in router.status():
    print(s)

# 5) Handle the case where every provider is down
try:
    router.ask("Hello")
except AllProvidersFailed as e:
    print("Everything failed:", e.errors)
