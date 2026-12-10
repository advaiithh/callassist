"""Versioned prompt files in ``ai/prompts/`` and their strict renderer.

Prompts use the same ``{{slot}}`` syntax and the same rules as the legal
templates: every slot needs a value, unknown values are an error, and
rendering is a single pass. Values are untrusted (they may contain the
citizen's words), so the ``<<<`` / ``>>>`` markers that fence citizen text are
stripped from them, and a message can never "close" its own fence.
"""

from __future__ import annotations

import functools
import re
from collections.abc import Mapping
from importlib import resources
from typing import Literal

PROMPT_VERSION = "v1"

PromptName = Literal[
    "extract", "followup", "draft_items", "translate", "transcribe", "to_english",
    "closure_check", "rti_reply_check", "read_document",
]  # fmt: skip
PROMPT_NAMES: tuple[PromptName, ...] = (
    "extract", "followup", "draft_items", "translate", "transcribe", "to_english",
    "closure_check", "rti_reply_check", "read_document",
)  # fmt: skip

_SLOT = re.compile(r"\{\{([a-z][a-z0-9_]*)\}\}")
_FENCE = re.compile(r"<<<|>>>")
_HEADER = re.compile(r"^### prompt: ([a-z_]+)\.(v\d+)$", re.MULTILINE)


class PromptError(ValueError):
    """The variables do not match the prompt's slots."""


@functools.cache
def load_prompt(name: PromptName) -> str:
    """Return the raw text of ``ai/prompts/<name>.v1.txt``."""
    path = resources.files("ai").joinpath("prompts", f"{name}.{PROMPT_VERSION}.txt")
    return path.read_text(encoding="utf-8")


def prompt_slots(name: PromptName) -> frozenset[str]:
    """Slot names the prompt needs."""
    return frozenset(_SLOT.findall(load_prompt(name)))


def render_prompt(name: PromptName, variables: Mapping[str, str]) -> str:
    """Fill a prompt's slots with fence-safe values."""
    needed = prompt_slots(name)
    missing = sorted(needed - variables.keys())
    unknown = sorted(variables.keys() - needed)
    if missing or unknown:
        msg = f"Prompt {name}: missing {missing}, unknown {unknown}."
        raise PromptError(msg)
    safe = {key: _FENCE.sub("", value) for key, value in variables.items()}
    return _SLOT.sub(lambda match: safe[match.group(1)], load_prompt(name))


def prompt_id(prompt: str) -> str | None:
    """``extract.v1`` for a rendered prompt (from its first-line header), else ``None``."""
    match = _HEADER.search(prompt)
    return f"{match.group(1)}.{match.group(2)}" if match else None


def fenced_block(prompt: str, label: str) -> str:
    """Return the text between ``<<<LABEL`` and ``LABEL>>>`` in a rendered prompt."""
    match = re.search(rf"<<<{label}\n(.*?)\n{label}>>>", prompt, re.DOTALL)
    return match.group(1) if match else ""
