import pytest

from agent.core.planner import PlannerError, parse_step


def test_parse_simple_json_step():
    step = parse_step('{"action": "list_dir", "args": {"path": "."}, "message": "listing"}')
    assert step.action == "list_dir"
    assert step.args == {"path": "."}
    assert step.done is False


def test_parse_strips_markdown_fence():
    raw = '```json\n{"action": "done", "message": "all set"}\n```'
    step = parse_step(raw)
    assert step.action == "done"
    assert step.done is True


def test_parse_rejects_unknown_action():
    with pytest.raises(PlannerError):
        parse_step('{"action": "launch_missiles"}')


def test_parse_rejects_invalid_json():
    with pytest.raises(PlannerError):
        parse_step("not json at all")
