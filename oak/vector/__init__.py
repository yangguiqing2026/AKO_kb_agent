"""向量层 — bge-m3 三向量 (Dense + Sparse + ColBERT)"""

from oak.vector.embedder import Embedder, build_sparse_lexicon, build_colbert_features, build_hybrid_metadata
from oak.vector.chroma_store import ChromaStore
