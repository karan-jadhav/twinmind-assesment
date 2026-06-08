import pytest
from pydantic import ValidationError

from backend.schemas.memories import MemoryExtractionResponse, MemoryPlanResponse


def test_memory_extraction_requires_initial_markdown_for_writable_memories():
    with pytest.raises(ValidationError, match="initial_markdown"):
        MemoryExtractionResponse.model_validate(
            {
                "memories": [
                    {
                        "type": "preference",
                        "title": "Fruit preference",
                        "summary": "The user likes mango.",
                        "evidence": "User said they like mango.",
                        "confidence": 0.9,
                        "stability": "stable",
                        "suggested_path": "/preferences/food/fruit.md",
                        "initial_markdown": "",
                        "tags": ["food", "fruit"],
                        "merge_intent": "append",
                    }
                ]
            }
        )


def test_memory_extraction_accepts_empty_initial_markdown_for_skip():
    response = MemoryExtractionResponse.model_validate(
        {
            "memories": [
                {
                    "type": "preference",
                    "title": "Duplicate preference",
                    "summary": "The transcript repeats an existing preference.",
                    "evidence": "User repeated an existing preference.",
                    "confidence": 0.8,
                    "stability": "stable",
                    "suggested_path": "/preferences/food/fruit.md",
                    "initial_markdown": "",
                    "tags": ["food", "fruit"],
                    "merge_intent": "skip",
                }
            ]
        }
    )

    assert response.memories[0].merge_intent == "skip"
    assert response.memories[0].initial_markdown == ""


def test_memory_plan_requires_markdown_for_create_operations():
    with pytest.raises(ValidationError, match="markdown"):
        MemoryPlanResponse.model_validate(
            {
                "operations": [
                    {
                        "action": "create",
                        "path": "/preferences/food/banana.md",
                        "markdown": "",
                        "reason": "No existing file covers this preference.",
                        "source_memory_indexes": [0],
                    }
                ]
            }
        )


def test_memory_plan_accepts_skip_without_path_or_markdown():
    plan = MemoryPlanResponse.model_validate(
        {
            "operations": [
                {
                    "action": "skip",
                    "path": "",
                    "markdown": "",
                    "reason": "Duplicate memory.",
                    "source_memory_indexes": [0],
                }
            ]
        }
    )

    assert plan.operations[0].action == "skip"
    assert plan.operations[0].path == ""
    assert plan.operations[0].markdown == ""


def test_memory_plan_accepts_delete_without_markdown():
    plan = MemoryPlanResponse.model_validate(
        {
            "operations": [
                {
                    "action": "delete",
                    "path": "/preferences/food/banana.md",
                    "markdown": "",
                    "reason": "Consolidated into fruit topic file.",
                    "source_memory_indexes": [0],
                }
            ]
        }
    )

    assert plan.operations[0].action == "delete"
    assert plan.operations[0].path == "/preferences/food/banana.md"
    assert plan.operations[0].markdown == ""
