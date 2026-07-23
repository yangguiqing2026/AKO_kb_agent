"""嵌入模型封装 — bge-m3 三向量 (Dense + Sparse + ColBERT)

优先使用 FlagEmbedding 本地模型（完整三向量），
降级到 Ollama（仅 Dense）。
"""

import json
from collections import Counter
from typing import Any, Dict, List, Optional

import aiohttp

from oak.exceptions import LLMError
from oak.utils.logging import logger


def _tokenize(text: str) -> List[str]:
    """中英文分词"""
    import re
    text = re.sub(r"\s+", " ", text or "").strip()
    if not text:
        return []
    tokens = re.findall(r"[\u4e00-\u9fa5]+|[A-Za-z0-9._\-]+", text)
    return [t.lower() for t in tokens if len(t) > 1]


def build_sparse_lexicon(text: str) -> Dict[str, float]:
    """构建稀疏词袋特征 (sparse_lexicon)"""
    tokens = _tokenize(text)
    if not tokens:
        return {}
    freq = Counter(tokens)
    total = sum(freq.values())
    return {token: round(weight / total, 6) for token, weight in freq.items()}


def build_colbert_features(text: str) -> List[Dict[str, Any]]:
    """构建 ColBERT token 列表 (colbert_tokens)"""
    tokens = _tokenize(text)
    return [{"token": token} for token in tokens if token]


def build_hybrid_metadata(text: str) -> Dict[str, str]:
    """构建入库时的三向量 metadata"""
    sparse = build_sparse_lexicon(text)
    colbert = build_colbert_features(text)
    return {
        "sparse_lexicon": json.dumps(sparse, ensure_ascii=False),
        "colbert_tokens": json.dumps(colbert, ensure_ascii=False),
    }


class Embedder:
    """bge-m3 三向量嵌入封装

    编码模式:
    - FlagEmbedding (本地): 完整 Dense + Sparse + ColBERT 三向量
    - Ollama (降级): 仅 Dense 向量

    入库时同时生成 sparse_lexicon 和 colbert_tokens metadata，
    检索时支持三向量混合检索。
    """

    def __init__(
        self,
        host: str = "http://localhost:11434",
        model: str = "bge-m3",
        use_flag_embedding: bool = True,
    ):
        self.host = host.rstrip("/")
        self.model = model
        self.flag_model = None

        # 尝试加载 FlagEmbedding 本地模型
        if use_flag_embedding:
            self._load_flag_model()

    def _load_flag_model(self) -> None:
        """加载 FlagEmbedding BGEM3FlagModel"""
        try:
            from FlagEmbedding import BGEM3FlagModel
            # 尝试常见路径
            for path in [
                "C:/Users/Yangyuehao/.cache/modelscope/BAAI/bge-m3",
                "BAAI/bge-m3",
            ]:
                try:
                    self.flag_model = BGEM3FlagModel(path, use_fp16=False, device="cpu")
                    logger.info("flag_embedding_loaded", path=path)
                    return
                except Exception:
                    continue
            logger.warning("flag_embedding_not_found, falling back to Ollama")
        except ImportError:
            logger.warning("FlagEmbedding not installed, falling back to Ollama")

    async def embed_text(self, text: str) -> List[float]:
        """对单条文本生成 Dense 嵌入向量"""
        # 优先 FlagEmbedding
        if self.flag_model is not None:
            try:
                output = self.flag_model.encode(
                    [text],
                    return_dense=True,
                    return_sparse=False,
                    return_colbert_vecs=False,
                )
                dense_vecs = output.get("dense_vecs")
                if dense_vecs is not None:
                    vec = dense_vecs[0]
                    return vec.tolist() if hasattr(vec, "tolist") else list(vec)
            except Exception as e:
                logger.warning("flag_embedding_encode_failed", error=str(e))

        # 降级到 Ollama
        return await self._ollama_embed(text)

    async def encode_triple(self, text: str) -> Dict[str, Any]:
        """三向量编码：返回 Dense + Sparse + ColBERT

        Returns:
            {
                "dense_vec": List[float],
                "sparse_lexicon": Dict[str, float],
                "colbert_vecs": List[List[float]],
                "metadata": Dict[str, str],  # 用于 ChromaDB metadata 存储
            }
        """
        result: Dict[str, Any] = {
            "dense_vec": [],
            "sparse_lexicon": {},
            "colbert_vecs": [],
            "metadata": {},
        }

        # FlagEmbedding 完整三向量
        if self.flag_model is not None:
            try:
                output = self.flag_model.encode(
                    [text],
                    return_dense=True,
                    return_sparse=True,
                    return_colbert_vecs=True,
                )

                # Dense
                dense_vecs = output.get("dense_vecs")
                if dense_vecs is not None:
                    vec = dense_vecs[0]
                    result["dense_vec"] = vec.tolist() if hasattr(vec, "tolist") else list(vec)

                # Sparse
                sparse_lex = output.get("lexical_weights")
                if sparse_lex is not None and len(sparse_lex) > 0:
                    lex = sparse_lex[0]
                    if isinstance(lex, dict):
                        result["sparse_lexicon"] = dict(lex)

                # ColBERT
                colbert = output.get("colbert_vecs")
                if colbert is not None:
                    vec = colbert[0]
                    if hasattr(vec, "tolist"):
                        result["colbert_vecs"] = vec.tolist()
                    elif isinstance(vec, list):
                        result["colbert_vecs"] = vec

                # 构建 metadata
                result["metadata"] = {
                    "sparse_lexicon": json.dumps(result["sparse_lexicon"], ensure_ascii=False),
                    "colbert_tokens": json.dumps(
                        [{"token": t} for t in result["sparse_lexicon"].keys()],
                        ensure_ascii=False,
                    ),
                }

                logger.debug("triple_encode_success",
                             dense_dim=len(result["dense_vec"]),
                             sparse_terms=len(result["sparse_lexicon"]),
                             colbert_tokens=len(result["colbert_vecs"]))
                return result

            except Exception as e:
                logger.warning("flag_triple_encode_failed", error=str(e))

        # 降级：Ollama 仅 Dense + 本地构建 Sparse/ColBERT metadata
        result["dense_vec"] = await self._ollama_embed(text)
        sparse = build_sparse_lexicon(text)
        colbert = build_colbert_features(text)
        result["sparse_lexicon"] = sparse
        result["metadata"] = {
            "sparse_lexicon": json.dumps(sparse, ensure_ascii=False),
            "colbert_tokens": json.dumps(colbert, ensure_ascii=False),
        }

        logger.debug("triple_encode_fallback",
                     dense_dim=len(result["dense_vec"]),
                     sparse_terms=len(sparse))
        return result

    async def _ollama_embed(self, text: str) -> List[float]:
        """通过 Ollama 生成 Dense 嵌入"""
        url = f"{self.host}/api/embeddings"
        payload = {"model": self.model, "prompt": text}
        try:
            async with aiohttp.ClientSession() as session:
                async with session.post(url, json=payload, timeout=aiohttp.ClientTimeout(total=30)) as resp:
                    if resp.status != 200:
                        text_resp = await resp.text()
                        raise LLMError(f"Embedding API error {resp.status}: {text_resp}")
                    data = await resp.json()
                    embedding = data.get("embedding")
                    if not embedding:
                        raise LLMError("Embedding API returned empty embedding")
                    return embedding
        except aiohttp.ClientError as e:
            raise LLMError(f"Embedding connection failed: {e}") from e

    async def embed_batch(self, texts: List[str]) -> List[List[float]]:
        """批量生成 Dense 嵌入向量"""
        results = []
        for text in texts:
            vec = await self.embed_text(text)
            results.append(vec)
        return results

    async def is_available(self) -> bool:
        """检查嵌入模型是否可用"""
        # 优先检查 FlagEmbedding
        if self.flag_model is not None:
            return True
        # 检查 Ollama
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(f"{self.host}/api/tags", timeout=aiohttp.ClientTimeout(total=5)) as resp:
                    if resp.status != 200:
                        return False
                    data = await resp.json()
                    models = [m.get("name", "") for m in data.get("models", [])]
                    return any(self.model in m for m in models)
        except Exception:
            return False
