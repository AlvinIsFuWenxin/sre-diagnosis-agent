"""Loader for Hugo-style markdown (the Kubernetes docs): strips front matter and shortcodes."""

import re
from pathlib import Path

from sre_agent.retrieval.models import Document

_FRONT_MATTER = re.compile(r"\A---\n(.*?)\n---\n", re.DOTALL)
_TOOLTIP = re.compile(r'\{\{<\s*glossary_tooltip\b[^>]*?\btext="([^"]*)"[^>]*>\}\}')
_SHORTCODE = re.compile(r"\{\{[<%].*?[>%]\}\}", re.DOTALL)


def clean_hugo(text: str) -> tuple[str | None, str]:
    """Return (title, body). The title comes from front matter and is put back as a heading."""
    title = None
    match = _FRONT_MATTER.match(text)
    if match:
        for line in match.group(1).splitlines():
            if line.startswith("title:"):
                title = line[len("title:") :].strip().strip("\"'")
                break
        text = text[match.end() :]
    text = re.sub(r"<!--.*?-->", "", text, flags=re.DOTALL)
    text = _TOOLTIP.sub(r"\1", text)  # keep the term the page shows
    text = _SHORTCODE.sub("", text)  # drop the tag, keep what a paired block wraps
    text = re.sub(r"\n{3,}", "\n\n", text).strip("\n")
    body = f"# {title}\n\n{text}\n" if title else f"{text}\n"
    return title, body


def load_hugo_documents(
    docs_root: Path, subdirs: list[str], url_base: str, suffix: str = ".md"
) -> list[Document]:
    """Read pages under docs_root/<subdir>; the id is the path without suffix, url is citable."""
    docs_root = Path(docs_root)
    found: dict[str, Document] = {}
    for sub in subdirs:
        for path in sorted((docs_root / sub).rglob(f"*{suffix}")):
            rel = path.relative_to(docs_root)
            title, body = clean_hugo(path.read_text(encoding="utf-8"))
            if not body.replace(f"# {title}", "").strip():
                continue  # nothing but a title
            doc_id = rel.with_suffix("").as_posix()
            page = rel.parent.as_posix() if path.name == f"_index{suffix}" else doc_id
            found[doc_id] = Document(
                doc_id,
                body,
                {
                    "source": rel.as_posix(),
                    "title": title or path.stem,
                    "url": f"{url_base.rstrip('/')}/{page}/",
                },
            )
    return list(found.values())
