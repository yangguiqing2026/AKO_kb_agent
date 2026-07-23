"""LLM 路由 — Ollama 优先，MiniMax 回退，含 tenacity 重试"""

from typing import Optional

from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

from oak.config import OAKConfig
from oak.exceptions import LLMError
from oak.llm.minimax_client import MiniMaxClient
from oak.llm.ollama_client import OllamaClient
from oak.llm.prompts import PromptName, PromptRegistry, PromptTemplate
from oak.utils.logging import logger


class LLMRouter:
    """LLM 路由器：Ollama（本地）优先，MiniMax（远程）回退"""

    def __init__(self, config: OAKConfig, prompt_registry: Optional[PromptRegistry] = None):
        self.config = config

        self.ollama = OllamaClient(
            host=config.ollama_host,
            model=config.ollama_model,
        )
        self.minimax = MiniMaxClient(
            api_key=config.digestion.fallback_llm.api_key,
            base_url=config.digestion.fallback_llm.base_url,
            model=config.digestion.fallback_llm.model,
        )
        self.prompts = prompt_registry or PromptRegistry()

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=4, max=10),
        retry=retry_if_exception_type(LLMError),
        reraise=True,
    )
    async def generate(
        self,
        prompt_name: Optional[PromptName] = None,
        user_prompt: Optional[str] = None,
        system_prompt: Optional[str] = None,
        temperature: float = 0.3,
        max_tokens: int = 512,
        **kwargs,
    ) -> str:
        """生成文本，Ollama 优先 → Kimi 回退

        可通过 prompt_name 使用注册模板，也可直接传 user_prompt。
        """
        # 从模板构建
        if prompt_name and self.prompts:
            template = self.prompts.get(prompt_name)
            formatted = template.format(**kwargs)
            system_prompt = system_prompt or formatted["system"]
            user_prompt = formatted["user"]
            temperature = template.temperature
            max_tokens = template.max_tokens

        if not user_prompt:
            raise LLMError("user_prompt is required")

        # 尝试 Ollama
        try:
            result = await self.ollama.generate(
                prompt=user_prompt,
                system=system_prompt,
                temperature=temperature,
                max_tokens=max_tokens,
            )
            logger.debug("llm_ollama_success", prompt_name=prompt_name.value if prompt_name else "custom")
            return result
        except LLMError as e:
            logger.warning("llm_ollama_failed_trying_minimax", error=str(e))

        # 回退到 MiniMax
        try:
            result = await self.minimax.generate(
                prompt=user_prompt,
                system=system_prompt,
                temperature=temperature,
                max_tokens=max_tokens,
            )
            logger.info("llm_minimax_fallback_success", prompt_name=prompt_name.value if prompt_name else "custom")
            return result
        except LLMError as e:
            logger.error("llm_all_providers_failed", error=str(e))
            raise

    async def health_check(self) -> dict:
        """检查各 LLM 后端健康状态"""
        return {
            "ollama": await self.ollama.is_available(),
            "minimax": await self.minimax.is_available(),
        }
