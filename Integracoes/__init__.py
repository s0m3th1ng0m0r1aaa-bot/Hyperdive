"""Explicit, session-scoped vision providers for Hyperdive."""
import base64
import http.client
import io
import json
import os
import re
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

from chatgpt_plan import PlanError, instructions_for

FOLDER = Path(__file__).resolve().parent


@dataclass(frozen=True)
class Provider:
    name: str
    url: str
    model: str
    key_env: str = ""

    def __post_init__(self):
        parsed = urlsplit(self.url)
        if parsed.scheme not in ("http", "https") or not parsed.hostname:
            raise ValueError("Endereço inválido")
        if parsed.username or parsed.password or parsed.query or parsed.fragment:
            raise ValueError("Use o endereço sem dados de acesso")
        if parsed.scheme == "http" and parsed.hostname not in ("127.0.0.1", "::1", "localhost"):
            raise ValueError("Serviços externos exigem HTTPS")
        if not parsed.path.endswith("/chat/completions") or parsed.port == 0:
            raise ValueError("Use a rota de Chat Completions")
        if not all(isinstance(v, str) and v.strip() and v.isprintable() for v in (self.name,self.model)):
            raise ValueError("Confira nome e modelo")
        if self.key_env and not re.fullmatch(r"HYPERDIVE_[A-Z0-9_]+", self.key_env):
            raise ValueError("Use uma variável HYPERDIVE_")

    @property
    def label(self):
        return f"{self.name} · {self.model} ({urlsplit(self.url).netloc})"

    def send(self, frame, delta, *, question="", locate=False, decision=None, cancel=None):
        if cancel and cancel.is_set():
            return
        parsed = urlsplit(self.url)
        headers = {"Content-Type": "application/json"}
        if self.key_env:
            key = os.environ.get(self.key_env)
            if not key:
                raise PlanError(f"Configure {self.key_env} e reabra o Hyperdive.")
            headers["Authorization"] = "Bearer " + key
        content = [{"type":"text", "text":instructions_for(question,locate,decision)}]
        if frame is not None:
            stream = io.BytesIO()
            frame.convert("RGB").save(stream, "PNG", compress_level=1)
            url = "data:image/png;base64," + base64.b64encode(stream.getvalue()).decode("ascii")
            content.append({"type":"image_url","image_url":{"url":url}})
        body = {"model":self.model, "stream":False, "messages":[{"role":"user","content":content}]}
        connection = http.client.HTTPSConnection if parsed.scheme=="https" else http.client.HTTPConnection
        client = connection(parsed.hostname, parsed.port, timeout=40)
        try:
            if cancel and cancel.is_set():
                return
            client.request("POST", parsed.path, json.dumps(body).encode(), headers)
            response = client.getresponse()
            if response.status != 200:
                raise PlanError(f"{self.name} respondeu com erro HTTP {response.status}.")
            raw = response.read(2**20 + 1)
            if len(raw)>2**20:
                raise PlanError("A resposta excedeu o limite.")
            choice = json.loads(raw)["choices"][0]
            text = choice["message"]["content"]
            if choice.get("finish_reason") not in (None,"stop") or not isinstance(text,str) or not 0<len(text.strip())<=65536:
                raise PlanError("A IA devolveu uma resposta incompleta.")
            if not cancel or not cancel.is_set():
                delta(text.strip())
        except (OSError, http.client.HTTPException):
            raise PlanError(f"Confira se {self.name} está disponível em {parsed.hostname}.") from None
        except (ValueError, TypeError, KeyError, IndexError, AttributeError):
            raise PlanError("Resposta incompatível com Chat Completions.") from None
        finally:
            client.close()


def profiles():
    for path in sorted(FOLDER.glob("*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8-sig"))
            yield path.name, Provider(**data)
        except (ValueError, TypeError, OSError, AttributeError):
            yield path.name, None
