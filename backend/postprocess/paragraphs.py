import re

SENTENCE_END = "。！？!?；;：:"
SKIP_PREFIXES = ("#", "!", "<", "|", "-", "*", ">", "<!--")


def _special(line: str) -> bool:
    stripped = line.strip()
    if not stripped:
        return True
    return stripped.startswith(SKIP_PREFIXES)


def _needs_space(left: str, right: str) -> bool:
    if not left or not right:
        return False
    return left[-1].isascii() and left[-1].isalnum() and right[0].isascii() and right[0].isalnum()


def _join(left: str, right: str) -> str:
    if left.rstrip().endswith("-") and right[:1].islower():
        return left.rstrip()[:-1] + right
    separator = " " if _needs_space(left, right) else ""
    return left.rstrip() + separator + right.lstrip()


def merge_paragraphs(text: str) -> str:
    output: list[str] = []
    pending = ""
    for line in text.splitlines():
        if _special(line):
            if pending:
                output.append(pending)
                pending = ""
            output.append(line.rstrip())
            continue
        if pending and line[:1].isspace():
            output.append(pending)
            pending = line.strip()
            continue
        if pending and (pending.rstrip().endswith(tuple(SENTENCE_END)) or line[:1].isupper()):
            output.append(pending)
            pending = line.strip()
            continue
        pending = _join(pending, line) if pending else line.strip()
    if pending:
        output.append(pending)

    compacted: list[str] = []
    for line in output:
        if not line.strip() and compacted and not compacted[-1].strip():
            continue
        compacted.append(line.rstrip())
    return "\n".join(compacted).strip()


def compact_blank_lines(text: str) -> str:
    return re.sub(r"\n{3,}", "\n\n", text).strip()
