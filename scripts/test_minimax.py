"""Test MiniMax API response"""
import asyncio
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from oak.llm.minimax_client import MiniMaxClient
from oak.config import OAKConfig

async def main():
    cfg = OAKConfig.from_yaml(Path(".oakrc.yaml"))
    client = MiniMaxClient(
        api_key=cfg.digestion.fallback_llm.api_key,
        base_url=cfg.digestion.fallback_llm.base_url,
        model=cfg.digestion.fallback_llm.model,
    )
    
    # Test summarize prompt
    result = await client.generate(
        prompt="请分析以下文档内容，提取摘要和关键实体。以JSON格式返回：{\"summary\": \"摘要\", \"entities\": [\"实体1\", \"实体2\"], \"value_proposition\": \"价值主张\"}\n\n文档内容：这是一份关于建筑技术方案的文件，主要介绍了新型轻质墙板的应用。",
        system="你是一个专业的文档分析助手。请严格按照要求的JSON格式返回结果，不要添加任何其他内容。",
        temperature=0.3,
        max_tokens=512,
    )
    
    print("=== MiniMax Response ===")
    print(repr(result))
    print("=== End ===")

asyncio.run(main())
