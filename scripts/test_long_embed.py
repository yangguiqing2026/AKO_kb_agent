"""Test embedder with long text"""
import asyncio
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from oak.vector.embedder import Embedder

async def main():
    embedder = Embedder(use_flag_embedding=False)
    # Simulate long document content
    long_text = "这是一段测试文本。" * 500  # About 5000 chars
    print(f"Testing with {len(long_text)} chars...")
    try:
        result = await asyncio.wait_for(
            embedder._ollama_embed(long_text),
            timeout=35
        )
        print(f"Success! Vector dim: {len(result)}")
    except asyncio.TimeoutError:
        print("TIMEOUT after 35 seconds")
    except Exception as e:
        print(f"Error: {type(e).__name__}: {e}")

asyncio.run(main())
