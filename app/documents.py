"""The business documents: split into pieces, and check how answers cite them."""
import re

from app.config import ROOT

FOLDER = ROOT / "knowledge" / "documents"
MAX_CHARS = 700  # about the size of a few paragraphs


def chunk(markdown: str, max_chars: int = MAX_CHARS) -> list[tuple[str, str]]:
    """Split one document into (source, text), where source is "Title, Section".

    A chunk never crosses a section, and a long section is split only between
    paragraphs, so no sentence is cut in half. Lines starting with ">" are notes.
    """
    title, chunks = "", []
    for block in markdown.split("\n\n"):
        block = " ".join(block.split())
        if not block or block.startswith(">"):
            continue
        if block.startswith("# "):
            title = block[2:]
        elif block.startswith("## "):
            chunks.append([f"{title}, {block[3:]}", ""])
        else:
            if not chunks:
                chunks.append([title, ""])
            source, text = chunks[-1]
            if text and len(text) + len(block) > max_chars:
                chunks.append([source, block])
            else:
                chunks[-1][1] = f"{text} {block}".strip()

    named, seen = [], {}
    for source, text in chunks:
        if text:
            seen[source] = seen.get(source, 0) + 1
            named.append((source if seen[source] == 1 else f"{source} (part {seen[source]})", text))
    return named


def all_chunks() -> list[tuple[str, str]]:
    return [piece for path in sorted(FOLDER.glob("*.md")) for piece in chunk(path.read_text(encoding="utf-8"))]


def cited_numbers(answer: str, count: int) -> list[int]:
    """The extracts an answer cites, as [1] or [1, 2]. Empty if it cites none or an unknown one."""
    cited = {int(number) for group in re.findall(r"\[([\d, ]+)\]", answer)
             for number in re.findall(r"\d+", group)}
    return sorted(cited) if cited and all(1 <= n <= count for n in cited) else []
