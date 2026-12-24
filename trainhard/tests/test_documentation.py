import re
from dataclasses import fields, is_dataclass
from inspect import isclass, isfunction
from pathlib import Path

import pytest
from numpydoc.docscrape import ClassDoc

import trainhard
import trainhard.analytics as analytics
import trainhard.io as io

PUBLIC_MODULES = (trainhard, io, analytics)
REFERENCE_DIR = Path(__file__).parents[1] / "doc" / "reference"
NAME_PATTERN = r"trainhard(?:\.[A-Za-z_][A-Za-z0-9_]*)+"


def _public_dataclasses() -> list[type]:
    return [
        obj
        for module in PUBLIC_MODULES
        for name in module.__all__
        if isclass(obj := getattr(module, name)) and is_dataclass(obj)
    ]


@pytest.mark.parametrize(
    "cls",
    _public_dataclasses(),
    ids=lambda cls: f"{cls.__module__}.{cls.__name__}",
)
def test_public_dataclass_attributes_are_documented(cls: type) -> None:
    documented = {attribute.name for attribute in ClassDoc(cls)["Attributes"]}
    missing = [field.name for field in fields(cls) if field.name not in documented]

    assert not missing, f"{cls.__name__} fields missing from Attributes: {missing}"


def test_all_public_names_are_in_the_api_reference() -> None:
    reference = "\n".join(
        path.read_text(encoding="utf-8") for path in sorted(REFERENCE_DIR.glob("*.rst"))
    )
    autosummary_entries = set(re.findall(rf"^\s{{3}}({NAME_PATTERN})\s*$", reference, re.MULTILINE))
    alias_entries = set(re.findall(rf"`({NAME_PATTERN})\s+<[^`]+>`", reference))
    data_entries = set(
        re.findall(rf"^\.\. py:data::\s+({NAME_PATTERN})\s*$", reference, re.MULTILINE)
    )

    missing = []
    for module in PUBLIC_MODULES:
        for name in module.__all__:
            public_name = f"{module.__name__}.{name}"
            obj = getattr(module, name)
            if isfunction(obj) or isclass(obj):
                entries = autosummary_entries | alias_entries
            else:
                entries = data_entries
            if public_name not in entries:
                missing.append(public_name)

    assert not missing, f"Public names missing from the API reference: {missing}"
