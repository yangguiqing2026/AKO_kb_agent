"""Test JSON parsing"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from oak.llm.output_parser import parse_llm_json, SUMMARIZE_SCHEMA

# Simulate MiniMax response
raw = '''```json
{
  "summary": "这是一份关于建筑技术方案的文件，主要介绍了新型轻质墙板的应用。",
  "entities": ["建筑技术方案", "新型轻质墙板"],
  "value_proposition": "文档未明确提供价值主张信息"
}
```'''

print("Input:")
print(repr(raw))
print()

result = parse_llm_json(raw, SUMMARIZE_SCHEMA)
print("Result:", result)
