"""Test prompt formatting"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from oak.llm.prompts import PromptRegistry, PromptName

prompt_dir = Path(__file__).resolve().parent.parent / "oak" / "prompts"
registry = PromptRegistry(prompt_dir)

template = registry.get(PromptName.SUMMARIZE)
formatted = template.format(document_content="这是一份关于建筑技术方案的文件，主要介绍了新型轻质墙板的应用。")

print("=== System Prompt ===")
print(formatted["system"])
print()
print("=== User Prompt ===")
print(formatted["user"])
print()
print("=== Temperature ===")
print(formatted["temperature"])
