"""LLM 输出解析 — JSON 解析 + Schema 校验"""

import json
from typing import Any, Dict

from jsonschema import ValidationError, validate

from oak.utils.logging import logger


# ── JSON Schema 定义 ────────────────────────────────────────────

SUMMARIZE_SCHEMA: Dict[str, Any] = {
    "type": "object",
    "required": ["summary", "entities", "value_proposition"],
    "properties": {
        "summary": {"type": "string", "minLength": 10},
        "entities": {"type": "array", "items": {"type": "string"}},
        "value_proposition": {"type": "string"},
        "key_decisions": {"type": "array", "items": {"type": "string"}},
    },
}

TAG_INFERENCE_SCHEMA: Dict[str, Any] = {
    "type": "object",
    "required": ["tags"],
    "properties": {
        "tags": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["tag", "confidence", "reason"],
                "properties": {
                    "tag": {"type": "string", "pattern": r"^(type|domain|status|priority|source)/"},
                    "confidence": {"type": "number", "minimum": 0, "maximum": 1},
                    "reason": {"type": "string", "minLength": 5},
                },
            },
        }
    },
}

LINK_DISCOVERY_SCHEMA: Dict[str, Any] = {
    "type": "object",
    "required": ["should_link", "link_type", "confidence", "reason"],
    "properties": {
        "should_link": {"type": "boolean"},
        "link_type": {"type": "string", "enum": ["direct", "method", "bridge", "complementary"]},
        "confidence": {"type": "number", "minimum": 0, "maximum": 1},
        "reason": {"type": "string"},
        "suggested_link_text": {"type": "string"},
    },
}


def parse_llm_json(raw: str, schema: Dict[str, Any] | None = None) -> Dict[str, Any]:
    """安全解析 LLM 输出的 JSON，可选 Schema 校验

    Args:
        raw: LLM 原始输出
        schema: 可选 JSON Schema 进行校验

    Returns:
        解析后的字典，失败返回空字典
    """
    try:
        # 清理可能的 markdown 代码块包裹
        cleaned = raw.strip()
        if cleaned.startswith("```json"):
            cleaned = cleaned[7:].strip()
        if cleaned.startswith("```"):
            cleaned = cleaned[3:].strip()
        if cleaned.endswith("```"):
            cleaned = cleaned[:-3].strip()

        data = json.loads(cleaned)

        if schema:
            validate(data, schema)

        return data

    except json.JSONDecodeError as e:
        logger.error(f"llm_json_parse_failed: {raw[:500]}", error=str(e))
        return {}
    except ValidationError as e:
        logger.error(f"llm_json_schema_validation_failed: {raw[:500]}", error=str(e))
        return {}
