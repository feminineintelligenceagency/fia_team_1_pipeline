"""Pre-flight check: confirm the key works and the model name is real.

Runs one tiny request rather than a full generation, so a bad key or a wrong
model name costs a few tokens instead of a whole batch.

    .venv/Scripts/python preflight.py
"""
import os
import sys
from pathlib import Path

from dotenv import load_dotenv
from openai import OpenAI

HERE = Path(__file__).parent
load_dotenv(HERE / ".env")

key = os.environ.get("OPENAI_API_KEY")
model = os.environ.get("OPENAI_GENERATOR_MODEL") or "gpt-5.4-mini-2026-03-17"

if not key:
    sys.exit("no OPENAI_API_KEY found. Copy .env.example to .env and add your key.")
print(f"key found: {key[:7]}...{key[-4:]}  ({len(key)} chars)")
print(f"model    : {model}")

client = OpenAI(api_key=key)

try:
    ids = {m.id for m in client.models.list()}
    print(f"account can see {len(ids)} models")
    if model in ids:
        print(f"OK: '{model}' is available on this account")
    else:
        near = sorted(m for m in ids if m.startswith(model.split("-")[0]))[:12]
        print(f"WARNING: '{model}' NOT in this account's model list.")
        print("         closest available:", ", ".join(near) or "(none)")
except Exception as e:
    print(f"could not list models: {e}")

print("\nsending one minimal request...")
try:
    r = client.chat.completions.create(
        model=model,
        messages=[{"role": "user", "content": "Reply with the single word: ready"}],
        max_completion_tokens=2048,
    )
    print("response:", (r.choices[0].message.content or "").strip())
    print("\nPRE-FLIGHT PASSED - safe to run team1_pipeline.py")
except Exception as e:
    print(f"\nPRE-FLIGHT FAILED: {type(e).__name__}: {e}")
    sys.exit(1)
