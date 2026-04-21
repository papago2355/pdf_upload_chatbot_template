from typing import AsyncIterator, Iterable
import httpx
import json

from .config import get_settings


class OllamaClient:
    def __init__(self) -> None:
        s = get_settings()
        self.base = s.ollama_base_url.rstrip("/")
        self.llm_model = s.ollama_llm_model
        self.embed_model = s.ollama_embed_model
        self._client = httpx.AsyncClient(timeout=httpx.Timeout(600.0, connect=10.0))

    async def aclose(self) -> None:
        await self._client.aclose()

    async def embed(self, texts: Iterable[str]) -> list[list[float]]:
        out: list[list[float]] = []
        for t in texts:
            r = await self._client.post(
                f"{self.base}/api/embeddings",
                json={"model": self.embed_model, "prompt": t},
            )
            r.raise_for_status()
            out.append(r.json()["embedding"])
        return out

    async def generate(self, prompt: str, system: str | None = None, temperature: float = 0.2) -> str:
        payload = {
            "model": self.llm_model,
            "prompt": prompt,
            "stream": False,
            "keep_alive": "30m",
            "options": {"temperature": temperature, "num_ctx": 8192},
        }
        if system:
            payload["system"] = system
        r = await self._client.post(f"{self.base}/api/generate", json=payload)
        r.raise_for_status()
        return r.json().get("response", "")

    async def chat_stream(
        self,
        messages: list[dict],
        system: str | None = None,
        temperature: float = 0.3,
    ) -> AsyncIterator[str]:
        msgs = list(messages)
        if system:
            msgs = [{"role": "system", "content": system}] + msgs
        payload = {
            "model": self.llm_model,
            "messages": msgs,
            "stream": True,
            "keep_alive": "30m",
            "options": {"temperature": temperature, "num_ctx": 8192},
        }
        async with self._client.stream("POST", f"{self.base}/api/chat", json=payload) as r:
            r.raise_for_status()
            async for line in r.aiter_lines():
                if not line:
                    continue
                try:
                    obj = json.loads(line)
                except json.JSONDecodeError:
                    continue
                msg = obj.get("message", {}).get("content")
                if msg:
                    yield msg
                if obj.get("done"):
                    break
