"""Test embedder timeout"""
import asyncio
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from oak.vector.embedder import Embedder

async def main():
    embedder = Embedder(use_flag_embedding=False)  # Skip FlagEmbedding loading
    print("Testing Ollama embed timeout...")
    try:
        result = await asyncio.wait_for(
            embedder._ollama_embed("test text"),
            timeout=35
        )
        print(f"Result: {result[:5]}...")
    except asyncio.TimeoutError:
        print("TIMEOUT after 35 seconds")
    except Exception as e:
        print(f"Error: {type(e).__name__}: {e}")

asyncio.run(main())
