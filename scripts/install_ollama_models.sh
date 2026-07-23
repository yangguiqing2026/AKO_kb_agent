#!/bin/bash
# 安装 OAK Agent 所需的 Ollama 模型

echo "=== OAK Agent — Ollama 模型安装 ==="

# 嵌入模型
echo "[1/2] 安装嵌入模型: nomic-embed-text"
ollama pull nomic-embed-text

# LLM 模型
echo "[2/2] 安装 LLM 模型: qwen2.5:7b"
ollama pull qwen2.5:7b

echo ""
echo "=== 安装完成 ==="
echo "验证: ollama list"
