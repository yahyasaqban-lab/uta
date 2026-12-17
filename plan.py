"""Uta — Plan mode (/plan + /execute).

Structured planning before execution.
Generates a plan, saves it to .uta/plans/, and executes step by step.

Usage:
  /plan "refactor auth module"    → generates plan
  /execute                          → execute the current plan
  /plan_status                      → show current plan status
"""

import json, re
from datetime import datetime
from pathlib import Path


from config import UTA_DIR

PLANS_DIR = UTA_DIR / "plans"


class Plan:
    """A structured plan with steps, status, and execution tracking."""

    def __init__(self, title: str, steps: list[str]):
        self.title = title
        self.steps = [{"id": i, "content": s, "status": "pending"} for i, s in enumerate(steps)]
        self.created = datetime.now().isoformat()
        self.updated = self.created
        self.current_step = 0

    @property
    def is_complete(self) -> bool:
        return all(s["status"] == "completed" for s in self.steps)

    @property
    def is_failed(self) -> bool:
        return any(s["status"] == "failed" for s in self.steps)

    def next_step(self) -> dict | None:
        for s in self.steps:
            if s["status"] == "pending":
                s["status"] = "in_progress"
                self.updated = datetime.now().isoformat()
                self.current_step = s["id"]
                return s
        return None

    def mark_step(self, step_id: int, status: str, notes: str = ""):
        for s in self.steps:
            if s["id"] == step_id:
                s["status"] = status
                if notes:
                    s["notes"] = notes
                self.updated = datetime.now().isoformat()
                break

    def to_dict(self) -> dict:
        return {
            "title": self.title,
            "steps": self.steps,
            "created": self.created,
            "updated": self.updated,
            "current_step": self.current_step,
        }

    def to_markdown(self) -> str:
        lines = [f"# Plan: {self.title}", f"Created: {self.created}", f"Updated: {self.updated}", ""]
        icons = {"pending": "⬜", "in_progress": "🔄", "completed": "✅", "failed": "❌"}
        for s in self.steps:
            icon = icons.get(s["status"], "⬜")
            lines.append(f"{icon} **Step {s['id']+1}**: {s['content']}")
            if s.get("notes"):
                lines.append(f"   _{s['notes']}_")
        return "\n".join(lines)

    @classmethod
    def from_dict(cls, data: dict) -> "Plan":
        p = cls(data["title"], [])
        p.steps = data["steps"]
        p.created = data.get("created", datetime.now().isoformat())
        p.updated = data.get("updated", p.created)
        p.current_step = data.get("current_step", 0)
        return p


class PlanManager:
    """Manages plan creation, storage, and execution."""

    def __init__(self):
        PLANS_DIR.mkdir(parents=True, exist_ok=True)
        self._current: Plan | None = None
        self._load_current()

    def _current_path(self) -> Path:
        return PLANS_DIR / "_current.json"

    def _load_current(self):
        p = self._current_path()
        if p.exists():
            try:
                data = json.loads(p.read_text())
                self._current = Plan.from_dict(data)
            except Exception:
                self._current = None

    def _save_current(self):
        if self._current:
            self._current_path().write_text(json.dumps(self._current.to_dict(), indent=2))

    def create_plan(self, goal: str, steps: list[str]) -> str:
        """Create a new plan from a goal and steps."""
        self._current = Plan(goal, steps)
        self._save_current()
        return self._current.to_markdown()

    def generate_plan(self, goal: str, model_response: str) -> str:
        """Generate a plan from the user's goal using the agent's structured output."""
        # Expects model to output numbered steps
        steps = re.findall(r'(?:^|\n)\s*\d+[.)]\s*(.+?)(?=\n\s*\d+[.)]\s*|$)', model_response, re.DOTALL)
        if not steps:
            # Try bullet points
            steps = re.findall(r'(?:^|\n)\s*[-*]\s*(.+?)(?=\n\s*[-*]\s*|$)', model_response, re.DOTALL)
        if not steps:
            # Split by sentences if no structured format
            steps = [s.strip() for s in goal.split(",") if s.strip()]

        cleaned = [s.strip() for s in steps if s.strip()][:10]
        if not cleaned:
            cleaned = [goal]  # Fallback: single step

        return self.create_plan(goal, cleaned)

    def next_step(self) -> str:
        """Get the next pending step to execute."""
        if not self._current:
            return "No active plan. Create one with /plan first."
        s = self._current.next_step()
        if s is None:
            if self._current.is_complete:
                return f"✅ Plan '{self._current.title}' is complete!"
            return "⚠️ No pending steps found."
        self._save_current()
        return f"**Step {s['id']+1}/{len(self._current.steps)}**: {s['content']}"

    def complete_step(self, step_id: int | None = None, notes: str = ""):
        """Mark a step as completed."""
        if not self._current:
            return "No active plan."
        sid = step_id if step_id is not None else self._current.current_step
        self._current.mark_step(sid, "completed", notes)
        self._save_current()
        return f"✅ Completed step {sid + 1}"

    def fail_step(self, step_id: int | None = None, reason: str = ""):
        """Mark a step as failed."""
        if not self._current:
            return "No active plan."
        sid = step_id if step_id is not None else self._current.current_step
        self._current.mark_step(sid, "failed", reason)
        self._save_current()
        return f"❌ Failed step {sid + 1}: {reason}"

    def status(self) -> str:
        """Show current plan status."""
        if not self._current:
            return "No active plan."
        return self._current.to_markdown()

    def list_plans(self) -> str:
        """List all saved plans."""
        plans = sorted(PLANS_DIR.glob("*.json"))
        if not plans:
            return "No saved plans."
        lines = []
        for p in plans:
            if p.name == "_current.json":
                continue
            try:
                data = json.loads(p.read_text())
                title = data.get("title", p.stem)
                steps = len(data.get("steps", []))
                completed = sum(1 for s in data.get("steps", []) if s.get("status") == "completed")
                lines.append(f"  {p.stem}: {title} ({completed}/{steps} steps)")
            except Exception:
                lines.append(f"  {p.stem}: (corrupted)")
        return "\n".join(lines) if lines else "No saved plans."

    def load_plan(self, name: str) -> str:
        """Load a saved plan by name."""
        p = PLANS_DIR / f"{name}.json"
        if not p.exists():
            return f"Plan '{name}' not found."
        try:
            data = json.loads(p.read_text())
            self._current = Plan.from_dict(data)
            self._save_current()
            return f"Loaded plan: {self._current.title}\n\n{self._current.to_markdown()}"
        except Exception as e:
            return f"Failed to load plan: {e}"
