"""LLM decision policy: CSI motion features -> text prompt -> local OpenAI-compatible LLM -> action."""
import json
import re
import threading
import time
import urllib.request

ACTIONS = ("GO", "SLOW", "PAUSE")

LLM_SYSTEM = (
    "You are the safety controller of a small ground robot. You cannot see; you only get motion "
    "summaries from Wi-Fi channel state information (CSI) measured between two fixed antennas near "
    "the robot's path. 'ratio' is the current motion level relative to the room's learned idle level: "
    "1.0 means nothing is moving, and values up to about 1.3 are normal sensor noise; around 2 or more "
    "means something is clearly moving near the robot (a walking person typically gives 3-5). "
    "Choose the robot's action: GO when the area is calm, "
    "SLOW when activity is fading or ambiguous, PAUSE when something is moving nearby. Prefer PAUSE "
    "when unsure about a possible person. Reply only with the JSON object."
)


_CONTEXT = (
    "You are the safety controller of a small ground robot. You cannot see; you only get motion "
    "summaries from Wi-Fi channel state information (CSI) measured between two fixed antennas near "
    "the robot's path. 'ratio' is the current motion level relative to the room's learned idle level: "
    "1.0 means nothing is moving, and values up to about 1.3 are normal sensor noise; around 2 or more "
    "means something is clearly moving near the robot (a walking person typically gives 3-5). "
)

# Prompt variants compared offline (tools/replay_eval.py --prompt). 'v1' is the original prompt.
PROMPTS = {
    "v1": {"system": LLM_SYSTEM, "actions": ACTIONS, "history": 5},
    "v2_binary": {
        "system": _CONTEXT + "Choose the robot's action: PAUSE if something is moving near the robot now or "
                             "was moving within the last 2 seconds, otherwise GO. Reply only with the JSON object.",
        "actions": ("GO", "PAUSE"),
        "history": 5,
    },
    "v3_rules": {
        "system": _CONTEXT + "Choose the robot's action: PAUSE when something is moving nearby; SLOW only "
                             "when the last value is above 1.3 but no recent value reached 2; GO when the "
                             "current ratio and the 3 values before it are all below 1.3, even if there was "
                             "motion earlier. Reply only with the JSON object.",
        "actions": ACTIONS,
        "history": 10,
    },
}


def llm_schema(with_reason, actions=ACTIONS):
    props = {"action": {"type": "string", "enum": list(actions)}}
    required = ["action"]
    if with_reason:
        props["reason"] = {"type": "string", "maxLength": 80}
        required.append("reason")
    return {"type": "object", "properties": props, "required": required}


def describe(features, previous_action=None, history=5):
    """Compact text summary of recent CSI motion for the LLM. previous_action=None leaves it out."""
    values = features.get("ratio_hist_10", features["ratio_hist"])[-history:]
    hist = ", ".join(f"{r:.1f}" for r in values)
    text = (f"Motion ratio vs idle, last {len(values)} s (oldest->newest): {hist}. "
            f"Current ratio: {features['ratio']:.1f}. Peak in last 10 s: {features['peak_10s']:.1f}. "
            f"Seconds since calm (ratio < 1.3): {features['since_calm']:.0f}. "
            f"CSI frames/s: {features['fps']:.0f}.")
    if previous_action is not None:
        text += f" Previous action: {previous_action}."
    return text


def wait_until_idle(metrics_url, max_wait=30.0, poll=0.25):
    """Yield to other users of a shared vLLM server: wait while it has requests running or queued.

    Returns the seconds waited. Reads the server's Prometheus /metrics only (no changes to the server).
    """
    waited = 0.0
    while waited < max_wait:
        try:
            with urllib.request.urlopen(metrics_url, timeout=2) as r:
                text = r.read().decode("utf-8", "ignore")
        except Exception:
            return waited  # metrics unavailable: don't block
        busy = 0.0
        for line in text.splitlines():
            if line.startswith(("vllm:num_requests_running{", "vllm:num_requests_waiting{")):
                busy += float(line.rsplit(" ", 1)[-1])
        if busy == 0:
            return waited
        time.sleep(poll)
        waited += poll
    return waited


def ask_llm(url, model, prompt, with_reason=False, timeout=5.0, system=LLM_SYSTEM, actions=ACTIONS, api_key=None):
    """Returns (action, reason, latency_ms). Raises on network errors, timeouts or invalid replies."""
    body = {
        "model": model,
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}],
        "temperature": 0,
        # Generous limits: some models pad the JSON with whitespace, and a cut-off reply is unparseable.
        "max_tokens": 200 if with_reason else 24,
        "response_format": {"type": "json_schema",
                            "json_schema": {"name": "decision", "schema": llm_schema(with_reason, actions)}},
    }
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    req = urllib.request.Request(url, json.dumps(body).encode(), headers)
    t0 = time.perf_counter()
    with urllib.request.urlopen(req, timeout=timeout) as r:
        reply = json.load(r)
    latency_ms = (time.perf_counter() - t0) * 1000
    text = reply["choices"][0]["message"]["content"]
    try:
        content = json.loads(text)
    except ValueError:
        # Constrained decoding can end in a run of whitespace up to max_tokens (no closing brace). The action
        # comes first and is grammar-restricted to the enum, so recover it; the reason may be cut off.
        m_action = re.search(r'"action"\s*:\s*"([A-Z]+)"', text)
        m_reason = re.search(r'"reason"\s*:\s*"([^"]*)', text)
        if not m_action:
            raise
        content = {"action": m_action.group(1),
                   "reason": (m_reason.group(1) if m_reason else "") + " [reply cut off; action recovered]"}
    action = content.get("action")
    if action not in actions:
        raise ValueError(f"invalid action {action!r}")
    return action, content.get("reason", ""), latency_ms


def env_key(name):
    """An API key from the environment or (Windows) the user's saved environment variables. Never printed."""
    import os
    key = os.environ.get(name)
    if not key and os.name == "nt":
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as k:
                key = winreg.QueryValueEx(k, name)[0]
        except OSError:
            key = None
    return key


def _anthropic_api_key():
    """ANTHROPIC_API_KEY from the environment, or (Windows) from the user's saved environment variables,
    so a key set with `setx` works without restarting the calling program. Never printed."""
    import os
    key = os.environ.get("ANTHROPIC_API_KEY")
    if not key and os.name == "nt":
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as k:
                key = winreg.QueryValueEx(k, "ANTHROPIC_API_KEY")[0]
        except OSError:
            key = None
    return key


_claude_client = None


def ask_claude(model, prompt, system, actions, with_reason=False, effort="medium", max_tokens=16000):
    """Same contract as ask_llm, through the Anthropic Messages API (official SDK).

    Uses JSON-schema structured output for the same action enum. Sampling parameters (temperature) are not
    accepted by current Claude models, and thinking is adaptive; `effort` sets its depth. No model fallback:
    a refusal raises, so it is counted as an error instead of being answered by a different model.
    Returns (action, reason, latency_ms, usage).
    """
    global _claude_client
    import anthropic
    if _claude_client is None:
        _claude_client = anthropic.Anthropic(api_key=_anthropic_api_key())
    props = {"action": {"type": "string", "enum": list(actions)}}
    required = ["action"]
    if with_reason:
        props["reason"] = {"type": "string"}
        required.append("reason")
    schema = {"type": "object", "properties": props, "required": required, "additionalProperties": False}
    t0 = time.perf_counter()
    response = _claude_client.messages.create(
        model=model,
        max_tokens=max_tokens,
        system=system,
        messages=[{"role": "user", "content": prompt}],
        output_config={"effort": effort, "format": {"type": "json_schema", "schema": schema}},
    )
    latency_ms = (time.perf_counter() - t0) * 1000
    if response.stop_reason == "refusal":
        category = response.stop_details.category if response.stop_details else None
        raise RuntimeError(f"refusal ({category})")
    if response.stop_reason == "max_tokens":
        raise RuntimeError("hit max_tokens")
    content = json.loads(next(b.text for b in response.content if b.type == "text"))
    action = content.get("action")
    if action not in actions:
        raise ValueError(f"invalid action {action!r}")
    return action, content.get("reason", ""), latency_ms, response.usage


class LlmPolicy:
    """Asks the LLM for an action every `interval` seconds in a background thread (live edge server).

    On any LLM error the action becomes PAUSE (fail-safe).
    """

    def __init__(self, url, model, interval, with_reason=False, timeout=5.0, use_prev=True):
        self.url, self.model, self.interval = url, model, interval
        self.with_reason, self.timeout, self.use_prev = with_reason, timeout, use_prev
        self.lock = threading.Lock()
        self.features = None
        self.action = "GO"
        self.fresh = []  # (action, reason, latency_ms, prompt) not yet consumed by the main loop
        self.errors = 0
        threading.Thread(target=self._run, daemon=True).start()

    def update(self, features):
        with self.lock:
            self.features = dict(features)

    def current(self):
        with self.lock:
            return self.action

    def pop_fresh(self):
        with self.lock:
            out, self.fresh = self.fresh, []
            return out

    def _run(self):
        while True:
            started = time.time()
            with self.lock:
                features, previous = self.features, self.action
            if features is not None and features["ratio_hist"]:
                prompt = describe(features, previous if self.use_prev else None)
                try:
                    action, reason, latency_ms = ask_llm(self.url, self.model, prompt, self.with_reason, self.timeout)
                except Exception as e:
                    action, reason, latency_ms = "PAUSE", f"LLM error: {e}", None
                    with self.lock:
                        self.errors += 1
                with self.lock:
                    self.action = action
                    self.fresh.append((action, reason, latency_ms, prompt))
            time.sleep(max(0.0, self.interval - (time.time() - started)))


def ask_gemini(model, prompt, system, actions, api_key, timeout=60.0, thinking="low"):
    """Google Gemini native API (generateContent) with a JSON-schema answer. Returns (action, latency_ms).
    The OpenAI-compatible endpoint hung on the free tier (2026-11-27), so the native API is used."""
    schema = {"type": "OBJECT", "properties": {"action": {"type": "STRING", "enum": list(actions)}},
              "required": ["action"]}
    body = {"systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": 0, "responseMimeType": "application/json", "responseSchema": schema,
                                 "thinkingConfig": {"thinkingLevel": thinking}}}
    req = urllib.request.Request(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                                 json.dumps(body).encode(),
                                 {"Content-Type": "application/json", "x-goog-api-key": api_key})
    t0 = time.perf_counter()
    with urllib.request.urlopen(req, timeout=timeout) as r:
        reply = json.load(r)
    latency_ms = (time.perf_counter() - t0) * 1000
    text = reply["candidates"][0]["content"]["parts"][-1]["text"]
    action = json.loads(text).get("action")
    if action not in actions:
        raise ValueError(f"invalid action {action!r}")
    return action, latency_ms
