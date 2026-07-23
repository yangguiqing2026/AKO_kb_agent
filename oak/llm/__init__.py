"""LLM 封装层"""

from oak.llm.ollama_client import OllamaClient
from oak.llm.minimax_client import MiniMaxClient
from oak.llm.router import LLMRouter
from oak.llm.prompts import PromptName, PromptTemplate, PromptRegistry
from oak.llm.output_parser import parse_llm_json, SUMMARIZE_SCHEMA, TAG_INFERENCE_SCHEMA, LINK_DISCOVERY_SCHEMA
