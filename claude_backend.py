"""Run the pipeline's model calls on Claude, through Claude Code, on Lauren's
Claude subscription (11 Dec 2026). No OpenAI key and no per-use API bill.

Turned on by FIA_BACKEND=claude. Every model call in the pipeline goes through
team1_pipeline.create_completion(); with the switch on, that function calls
complete() below instead of OpenAI. The algorithm (premise, outline, post,
editor, tags, top-up, readers) and its prompts do not change.

How it signs in: the `claude` command reads CLAUDE_CODE_OAUTH_TOKEN, a token
Lauren makes once with `claude setup-token` and stores as a GitHub secret.
Runs then count against her Claude plan's usage limits instead of a bill.
Run locally, `claude` uses whatever account it is already signed in to.

Model: FIA_CLAUDE_MODEL (default "opus"). Each call is one fresh, tool-less
Claude Code turn with the pipeline's own system prompt.
"""

import json
import os
import re
import subprocess
import tempfile
import time

MODEL = os.environ.get("FIA_CLAUDE_MODEL") or "opus"
TIMEOUT_S = int(os.environ.get("FIA_CLAUDE_TIMEOUT") or 600)
RETRIES = 2

JSON_ONLY = ("\n\nANSWER FORMAT: reply with one JSON object and nothing else: no prose before "
             "or after it, no code fences.")


class _Msg:
    def __init__(self, content):
        self.content = content


class _Choice:
    def __init__(self, content):
        self.message = _Msg(content)


class _Response:
    """Shaped like the OpenAI response the pipeline reads: r.choices[0].message.content."""
    def __init__(self, content):
        self.choices = [_Choice(content)]


def _json_text(text):
    """The JSON object in Claude's answer, without fences or stray prose."""
    t = text.strip()
    t = re.sub(r"^```(?:json)?\s*|\s*```$", "", t)
    if t.startswith("{"):
        return t
    a, b = t.find("{"), t.rfind("}")
    return t[a:b + 1] if a != -1 and b > a else t


def complete(**kwargs):
    """Stand-in for chat.completions.create(**kwargs)."""
    system, user = "", []
    for m in kwargs.get("messages", []):
        if m["role"] == "system":
            system += m["content"]
        else:
            user.append(m["content"])
    fmt = (kwargs.get("response_format") or {}).get("type")
    if fmt == "json_schema":
        schema = kwargs["response_format"]["json_schema"]["schema"]
        system += JSON_ONLY + " The object must follow this JSON schema:\n" + json.dumps(schema)
    elif fmt == "json_object":
        system += JSON_ONLY

    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, encoding="utf-8") as f:
        f.write(system)
        sys_path = f.name
    cmd = ["claude", "-p", "--output-format", "json", "--model", MODEL,
           "--system-prompt-file", sys_path, "--tools", "",
           "--no-session-persistence", "--disable-slash-commands",
           "--strict-mcp-config", "--setting-sources", ""]
    last = None
    try:
        for attempt in range(RETRIES + 1):
            try:
                p = subprocess.run(cmd, input="\n\n".join(user), capture_output=True,
                                   text=True, timeout=TIMEOUT_S)
                out = json.loads(p.stdout) if p.stdout.strip() else {}
                if p.returncode != 0 or out.get("is_error"):
                    raise RuntimeError(f"claude exited {p.returncode}: "
                                       f"{(out.get('result') or p.stderr or '')[:300]}")
                text = out.get("result") or ""
                return _Response(_json_text(text) if fmt else text)
            except (RuntimeError, subprocess.TimeoutExpired, json.JSONDecodeError) as e:
                last = e
                time.sleep(10 * (attempt + 1))
        raise last
    finally:
        os.unlink(sys_path)
