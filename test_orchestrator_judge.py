"""Unit tests for Uta Orchestra cross-model adversarial judge & build_and_judge modes."""

import json
import sys
from pathlib import Path

UTA_DIR = Path(__file__).resolve().parent
if str(UTA_DIR) not in sys.path:
    sys.path.insert(0, str(UTA_DIR))

from config import Config
from orchestrator import Orchestra, parse_judge_json


class _FakeAgent:
    def __init__(self, responses, provider="fake", model="m1"):
        self.responses = list(responses)
        self.provider = provider
        self.model = model
        self.prompts = []

    def run(self, prompt: str) -> str:
        self.prompts.append(prompt)
        return self.responses.pop(0)


def test_parse_judge_json_fails_closed():
    bad = parse_judge_json("Looks fine to me", round_num=1, model="ollama/qwen")
    assert bad["verdict"] == "needs_work"
    assert len(bad["findings"]) == 1

    inconsistent = parse_judge_json(
        '{"verdict":"ship","summary":"ok","findings":[{"id":"F1","severity":"blocker","issue":"broken","triage":"open"}]}',
        round_num=1,
        model="anthropic/claude",
    )
    assert inconsistent["verdict"] == "needs_work"


def test_orchestra_build_and_judge_cross_model_loop(tmp_path):
    cfg = Config(tmp_path)
    cfg.settings["provider"] = "ollama"
    cfg.settings["model"] = "qwen2.5:7b"
    orch = Orchestra(tmp_path, cfg)

    builder = _FakeAgent(["built v1", "fixed v2"], provider="ollama", model="qwen2.5:7b")
    judge_responses = [
        json.dumps({
            "verdict": "needs_work",
            "summary": "Missing validation.",
            "findings": [{"id": "F1", "severity": "major", "file": "app.py", "issue": "No input check", "fix": "Validate input", "triage": "open"}],
        }),
        json.dumps({"verdict": "ship", "summary": "Validation added.", "findings": []}),
    ]
    seen_judge_cfgs = []

    def make_judge(jcfg):
        seen_judge_cfgs.append((jcfg.settings.get("provider"), jcfg.settings.get("model")))
        return _FakeAgent([judge_responses.pop(0)], provider=jcfg.settings["provider"], model=jcfg.settings["model"])

    res = orch.build_and_judge(
        "Build CLI parser",
        judge_provider="anthropic",
        judge_model="claude-sonnet-4-20250514",
        rounds=2,
        builder_factory=lambda _: builder,
        judge_factory=make_judge,
    )
    assert res["verdict"] == "ship"
    assert len(res["judge_rounds"]) == 2
    assert res["judge_rounds"][0]["self_judged"] is False
    assert seen_judge_cfgs == [("anthropic", "claude-sonnet-4-20250514"), ("anthropic", "claude-sonnet-4-20250514")]
    # Original config was not mutated
    assert cfg.settings["provider"] == "ollama" and cfg.settings["model"] == "qwen2.5:7b"
    # Judge rounds saved in shared .hayula/ format
    assert (tmp_path / ".hayula" / "judge_round_1.json").is_file()
    assert (tmp_path / ".hayula" / "judge_round_2.json").is_file()
