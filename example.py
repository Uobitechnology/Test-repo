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

# 5) Streaming: print the answer while it is being written
for chunk in router.chat_stream([{"role": "user", "content": "Count from 1 to 5."}]):
    if chunk["choices"]:
        print(chunk["choices"][0]["delta"].get("content") or "", end="", flush=True)
print()

# 6) Tool / function calling (OpenAI format, also works with the native Claude adapter)
tools = [{"type": "function", "function": {
    "name": "get_weather", "description": "Current weather for a city",
    "parameters": {"type": "object", "properties": {"city": {"type": "string"}}, "required": ["city"]}}}]
msg = router.chat([{"role": "user", "content": "What is the weather in Paris?"}], tools=tools)["choices"][0]["message"]
for call in msg.get("tool_calls") or []:
    print("Model wants to call:", call["function"]["name"], call["function"]["arguments"])

# 7) Handle the case where every provider is down
try:
    router.ask("Hello")
except AllProvidersFailed as e:
    print("Everything failed:", e.errors)
