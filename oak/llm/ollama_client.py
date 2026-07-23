"""Ollama 本地 LLM 客户端"""

from typing import Optional

import aiohttp

from oak.exceptions import LLMError
from oak.utils.logging import logger


class OllamaClient:
    """Ollama HTTP API 客户端"""

    def __init__(self, host: str = "http://localhost:11434", model: str = "qwen2.5:7b"):
        self.host = host.rstrip("/")
        self.model = model

    async def generate(
        self,
        prompt: str,
        system: Optional[str] = None,
        temperature: float = 0.3,
        max_tokens: int = 512,
        model: Optional[str] = None,
    ) -> str:
        """调用 Ollama 生成文本"""
        url = f"{self.host}/api/generate"
        payload = {
            "model": model or self.model,
            "prompt": prompt,
            "stream": False,
            "options": {
                "temperature": temperature,
                "num_predict": max_tokens,
            },
        }
        if system:
            payload["system"] = system

        try:
            async with aiohttp.ClientSession() as session:
                async with session.post(url, json=payload, timeout=aiohttp.ClientTimeout(total=60)) as resp:
                    if resp.status != 200:
                        text = await resp.text()
                        raise LLMError(f"Ollama API error {resp.status}: {text}")
                    data = await resp.json()
                    return data.get("response", "")
        except aiohttp.ClientError as e:
            raise LLMError(f"Ollama connection failed: {e}") from e

    async def chat(
        self,
        messages: list[dict],
        temperature: float = 0.3,
        max_tokens: int = 512,
        model: Optional[str] = None,
    ) -> str:
        """调用 Ollama Chat API"""
        url = f"{self.host}/api/chat"
        payload = {
            "model": model or self.model,
            "messages": messages,
            "stream": False,
            "options": {
                "temperature": temperature,
                "num_predict": max_tokens,
            },
        }

        try:
            async with aiohttp.ClientSession() as session:
                async with session.post(url, json=payload, timeout=aiohttp.ClientTimeout(total=60)) as resp:
                    if resp.status != 200:
                        text = await resp.text()
                        raise LLMError(f"Ollama chat API error {resp.status}: {text}")
                    data = await resp.json()
                    return data.get("message", {}).get("content", "")
        except aiohttp.ClientError as e:
            raise LLMError(f"Ollama chat connection failed: {e}") from e

    async def is_available(self) -> bool:
        """检查 Ollama 服务是否可用"""
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(f"{self.host}/api/tags", timeout=aiohttp.ClientTimeout(total=5)) as resp:
                    return resp.status == 200
        except Exception:
            return False
