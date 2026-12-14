from functools import cache
from pathlib import Path

_DIR = Path(__file__).parent / "prompts"


@cache
def load(name: str) -> str:
    return (_DIR / f"{name}.md").read_text(encoding="utf-8")


def render(name: str, **values) -> str:
    text = load(name)
    for k, v in values.items():
        text = text.replace("{" + k + "}", str(v))
    return text


def messages(name: str, **values) -> list[dict]:
    return [{"role": "system", "content": load("common")},
            {"role": "user", "content": render(name, **values)}]
