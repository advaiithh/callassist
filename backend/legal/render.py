"""A tiny, safe renderer for the fixed templates in ``legal/templates/``.

Templates are plain text with named slots like ``{{applicant_name}}``. They
contain no logic: every decision (what fee statement to use, how items are
numbered) is made in Python before rendering.

Safety rules:

* Every slot in the template must get a value, and every value must belong to
  a slot, so a typo in either fails loudly instead of leaving ``{{x}}`` in a
  letter.
* Rendering is a single pass, so a value that itself contains ``{{...}}`` is
  never expanded. Braces in values are also neutralised, so the output never
  contains a slot marker.
"""

from __future__ import annotations

import functools
import re
from collections.abc import Mapping, Sequence
from importlib import resources
from typing import Literal

TemplateName = Literal[
    "rti_6_1",
    "rti_19_1",
    "rti_19_3",
    "cpgrams_grievance",
    "cpgrams_appeal",
    "local_complaint",
]
TEMPLATE_NAMES: tuple[TemplateName, ...] = (
    "rti_6_1",
    "rti_19_1",
    "rti_19_3",
    "cpgrams_grievance",
    "cpgrams_appeal",
    "local_complaint",
)

_SLOT = re.compile(r"\{\{([a-z][a-z0-9_]*)\}\}")


class TemplateError(ValueError):
    """The values do not match the template's slots."""


@functools.cache
def load_template(name: TemplateName) -> str:
    """Return the raw text of a template."""
    return resources.files("legal").joinpath("templates", f"{name}.txt").read_text(encoding="utf-8")


def slots(name: TemplateName) -> frozenset[str]:
    """The slot names a template needs."""
    return frozenset(_SLOT.findall(load_template(name)))


def _neutralise(value: str) -> str:
    return value.replace("{{", "{ {").replace("}}", "} }")


def render(name: TemplateName, values: Mapping[str, str]) -> str:
    """Fill every slot of template ``name`` with ``values``."""
    needed = slots(name)
    missing = sorted(needed - values.keys())
    unknown = sorted(values.keys() - needed)
    if missing or unknown:
        msg = f"Template {name}: missing slots {missing}, unknown slots {unknown}."
        raise TemplateError(msg)
    safe = {key: _neutralise(value) for key, value in values.items()}
    return _SLOT.sub(lambda match: safe[match.group(1)], load_template(name))


def numbered(items: Sequence[str]) -> str:
    """Format items as ``1. ...`` lines; blank items are dropped."""
    cleaned = [" ".join(item.split()) for item in items if item.strip()]
    return "\n".join(f"{index}. {item}" for index, item in enumerate(cleaned, start=1))
