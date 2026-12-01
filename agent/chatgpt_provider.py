"""ChatGPT sign-in and structured turns through the user's installed OpenAI Codex CLI."""
import json
import os
import re
from pathlib import Path
import shutil
import subprocess
import tempfile
import uuid

from course_agent import TOOLS, redact_message


def run_cli(args, *, cwd=None, prompt=None, timeout=100):
    binary = shutil.which("codex.exe")
    if not binary:
        installed = Path(os.environ["LOCALAPPDATA"]) / "Programs/OpenAI/Codex/bin/codex.exe"
        binary = str(installed) if installed.is_file() else None
    if not binary:
        raise ValueError("Install the official OpenAI Codex CLI for Windows, then reopen Wolfpack Today.")
    profile = Path(os.environ["LOCALAPPDATA"]) / "WolfpackToday" / "chatgpt"
    profile.mkdir(parents=True, exist_ok=True)
    env = {k: v for k, v in os.environ.items() if not k.startswith(("CODEX_", "OPENAI_"))}
    env["CODEX_HOME"] = str(profile)
    cmd = [binary, "-c", 'cli_auth_credentials_store="file"', "-c", 'forced_login_method="chatgpt"', *args]
    try:
        result = subprocess.run(cmd, input=prompt, cwd=cwd or profile, env=env, timeout=timeout,
                                capture_output=True, encoding="utf-8", errors="replace",
                                creationflags=subprocess.CREATE_NO_WINDOW)
    except subprocess.TimeoutExpired:
        raise ValueError("ChatGPT timed out. Try signing in again or retry later.") from None
    if result.returncode:
        detail = (result.stderr + result.stdout).lower()
        if any(term in detail for term in ("usage limit", "rate limit", "quota")):
            raise ValueError("ChatGPT usage limit reached. Try again after your allowance resets.")
        raise ValueError("Codex could not complete the request. Check your ChatGPT sign-in, CLI version and network.")
    return result


def login():
    run_cli(["login"], timeout=360)


def logout():
    run_cli(["logout"])


def chatgpt_client(*, use_tools):
    def complete(messages):
        payload = {"messages": [redact_message(m) for m in messages]}
        if use_tools:
            payload["available_functions"] = [t["function"] for t in TOOLS]
            names = ["answer", *(t["function"]["name"] for t in TOOLS)]
            properties = {"action":{"type":"string","enum":names}, "content":{"type":"string"}}
            instructions = ("Act as the model in this course assistant conversation. Follow its system message. "
                            "For a function return its action and a JSON object serialized into content. "
                            "For a final answer set action to answer and content to the answer. Never execute tools yourself.")
        else:
            properties = {"content":{"type":"string"}}
            instructions = "Follow the supplied system message. Serialize the requested JSON value as a string in content."
        schema = {"type":"object","properties":properties,"required":list(properties),"additionalProperties":False}
        with tempfile.TemporaryDirectory(prefix="wolfpack-turn-") as folder:
            work = Path(folder)
            schema_path, output = work / "schema.json", work / "answer.json"
            schema_path.write_text(json.dumps(schema), encoding="utf-8")
            args = ["-a","never","-c",'web_search="disabled"']
            for feature in ("shell_tool","unified_exec","multi_agent","computer_use","plugins","hooks","image_generation"):
                args.extend(["--disable",feature])
            args += ["exec","--sandbox","read-only","--ephemeral","--ignore-user-config","--ignore-rules",
                     "--skip-git-repo-check","--output-schema",str(schema_path),"-o",str(output),"-"]
            result = run_cli(args, cwd=work, prompt=instructions+"\n"+json.dumps(payload,ensure_ascii=False))
            try:
                reply = json.loads(output.read_text(encoding="utf-8-sig"))
                content = reply["content"]
                if not isinstance(content,str):
                    raise ValueError()
                selected = re.search(r"(?m)^model:\s*([\w.-]+)\s*$", getattr(result,"stderr",""))
                if selected:
                    complete.model_used = selected[1]
                if not use_tools or reply["action"] == "answer":
                    return {"role":"assistant","content":content}
                if reply["action"] not in names or not isinstance(json.loads(content),dict):
                    raise ValueError()
                return {"role":"assistant","content":None,"tool_calls":[{
                    "id":uuid.uuid4().hex,"type":"function","function":{"name":reply["action"],"arguments":content}}]}
            except (OSError, KeyError, TypeError, ValueError):
                raise ValueError("ChatGPT returned an incomplete response. Please retry.") from None
    return complete
