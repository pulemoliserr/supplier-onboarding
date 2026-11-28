"""Model access behind one small interface, so the pipeline does not care which model runs.

    AnthropicModel   real calls to Claude through the Anthropic API.
                     Needs ANTHROPIC_API_KEY in your own .env (never commit it).
    OfflineModel     a stand-in with no AI at all (see offline.py), for tests, for demos
                     without a key, and as a rule-based baseline to compare against.

Every call returns a ModelReply with the text, the token counts and the time taken,
so the audit log and the cost estimate always have real numbers.
"""
import os
import time
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# Cheap and fast is enough for extraction and a three-sentence note. Override in .env.
DEFAULT_MODEL = "claude-haiku-5-5"


@dataclass
class ModelReply:
    text: str
    input_tokens: int
    output_tokens: int
    model: str
    seconds: float
    tokens_estimated: bool = False  # True when tokens are guessed (offline), not counted


def load_env(path=None):
    """Read KEY=VALUE lines from .env into os.environ (values already set win)."""
    path = Path(path or ROOT / ".env")
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


class AnthropicModel:
    """Claude through the Anthropic Messages API."""

    def __init__(self, model=None, max_tokens=1500, temperature=0.0):
        load_env()
        import anthropic  # imported here so offline runs do not need the package

        if not os.environ.get("ANTHROPIC_API_KEY"):
            raise RuntimeError("ANTHROPIC_API_KEY is not set. Put it in your own .env file.")
        self.client = anthropic.Anthropic()
        self.model = model or os.environ.get("ANTHROPIC_MODEL") or DEFAULT_MODEL
        self.max_tokens = max_tokens
        self.temperature = temperature

    def complete(self, system, user, task=None):
        """`task` is ignored here; the offline stand-in uses it to know which job it has."""
        start = time.perf_counter()
        response = self.client.messages.create(
            model=self.model,
            max_tokens=self.max_tokens,
            temperature=self.temperature,
            system=system,
            messages=[{"role": "user", "content": user}],
        )
        text = "".join(block.text for block in response.content if block.type == "text")
        return ModelReply(
            text=text,
            input_tokens=response.usage.input_tokens,
            output_tokens=response.usage.output_tokens,
            model=response.model,
            seconds=round(time.perf_counter() - start, 3),
        )


def estimate_tokens(text):
    """Rough rule of thumb: about 4 characters per token for English text."""
    return max(1, round(len(text) / 4))
