"""Test encode_triple"""
import asyncio
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from oak.vector.embedder import Embedder

async def main():
    embedder = Embedder(use_flag_embedding=False)
    text = "这是一段测试文本，用于测试三向量编码功能。" * 50  # About 1000 chars
    print(f"Testing encode_triple with {len(text)} chars...")
    try:
        result = await asyncio.wait_for(
            embedder.encode_triple(text),
            timeout=40
        )
        print(f"Success!")
        print(f"Dense vec dim: {len(result.get('dense_vec', []))}")
        print(f"Sparse lexicon terms: {len(result.get('sparse_lexicon', {}))}")
    except asyncio.TimeoutError:
        print("TIMEOUT after 40 seconds")
    except Exception as e:
        print(f"Error: {type(e).__name__}: {e}")

asyncio.run(main())
