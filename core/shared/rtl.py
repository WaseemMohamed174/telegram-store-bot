# shared/rtl.py

RLM = "\u200f"


def to_rtl(text: str) -> str:
    if not text:
        return text
    return "\n".join(
        f"{RLM}{line}" if line.strip() else line
        for line in text.split("\n")
    )
