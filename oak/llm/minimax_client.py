"""MiniMax API 客户端"""

from typing import Optional

import aiohttp

from oak.exceptions import LLMError
from oak.utils.logging import logger


class MiniMaxClient:
    """MiniMax API 客户端（OpenAI 兼容接口）"""

    def __init__(
        self,
        api_key: str = "",
        base_url: str = "https://api.minimax.chat/v1",
        model: str = "abab6.5s-chat",
    ):
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.model = model

    async def generate(
        self,
        prompt: str,
        system: Optional[str] = None,
        temperature: float = 0.3,
        max_tokens: int = 512,
        model: Optional[str] = None,
    ) -> str:
        """调用 MiniMax Chat API"""
        url = f"{self.base_url}/chat/completions"
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

        messages = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})

        payload = {
            "model": model or self.model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }

        try:
            async with aiohttp.ClientSession() as session:
                async with session.post(
                    url, json=payload, headers=headers,
                    timeout=aiohttp.ClientTimeout(total=30)
                ) as resp:
                    if resp.status != 200:
                        text = await resp.text()
                        raise LLMError(f"MiniMax API error {resp.status}: {text}")
                    data = await resp.json()
                    choices = data.get("choices", [])
                    if not choices:
                        raise LLMError("MiniMax returned empty choices")
                    return choices[0].get("message", {}).get("content", "")
        except aiohttp.ClientError as e:
            raise LLMError(f"MiniMax connection failed: {e}") from e

    async def is_available(self) -> bool:
        """检查 MiniMax API 是否可用（需要有效 API Key）"""
        return bool(self.api_key)
