"""Model clients. A model is anything with `name` and `complete(role, system, user) -> Reply`."""
import hashlib
import json
import os
import threading
import urllib.request
from dataclasses import asdict, dataclass
from pathlib import Path


@dataclass
class Reply:
    text: str
    prompt_tokens: int = 0
    completion_tokens: int = 0
    seconds: float = 0.0  # compute time reported by the server, so queueing between parallel workers is not counted


class OllamaModel:
    """Local Ollama chat model. Replies are cached on disk so that paired conditions see identical clean outputs."""

    def __init__(self, name, timeout=180, cache_dir=".cache", host=None):
        self.name, self.timeout = name, timeout
        self.host = host or os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434")
        self.cache = Path(cache_dir) / name.replace(":", "_")
        self._lock = threading.Lock()

    def complete(self, role, system, user):
        body = {
            "model": self.name,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "stream": False,
            "think": False,
            "format": "json",
            "options": {"temperature": 0, "seed": 7, "num_ctx": 8192, "num_predict": 2500},
        }
        raw = json.dumps(body, sort_keys=True).encode()
        path = self.cache / (hashlib.sha256(raw).hexdigest()[:24] + ".json")
        with self._lock:  # one request at a time: same result on any server setting
            if path.exists():
                return Reply(**json.loads(path.read_text()))
            req = urllib.request.Request(f"{self.host}/api/chat", data=raw, headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                d = json.load(resp)
            seconds = (d.get("prompt_eval_duration", 0) + d.get("eval_duration", 0)) / 1e9
            reply = Reply(d["message"]["content"], d.get("prompt_eval_count", 0), d.get("eval_count", 0), seconds)
            self.cache.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(asdict(reply)))
            return reply


class ScriptedModel:
    """Test double. `script(role, system, user)` returns the reply text, or raises."""

    def __init__(self, script, name="scripted"):
        self.script, self.name = script, name
        self.calls = []

    def complete(self, role, system, user):
        self.calls.append((role, system, user))
        return Reply(self.script(role, system, user), prompt_tokens=len(user) // 4, completion_tokens=10, seconds=0.01)
