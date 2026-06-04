import re
from dataclasses import dataclass

from sentence_transformers import SentenceTransformer

from config import settings

# Matches "Article 5", "Art. 5", "ARTICLE 12" — used as a lookahead so the
# header stays at the start of each split piece.
_ARTICLE_SPLIT_RE = re.compile(
    r'(?=\b(?:Article|Art\.)\s+\d+[\.\s])',
    re.IGNORECASE,
)

# Captures the article number token, e.g. "Article 143" or "Art. 5"
_ARTICLE_NUM_RE = re.compile(
    r'\b((?:Article|Art\.)\s+\d+)',
    re.IGNORECASE,
)

# Paragraph-level split points at line start: "1.", "(a)", "(iv)", etc.
_PARA_SPLIT_RE = re.compile(
    r'(?m)(?=^\s*(?:\d+\.|\([a-z0-9ivxlc]+\))\s)',
)


@dataclass
class ChunkMetadata:
    chunk_text: str
    article_number: str
    article_title: str
    char_start: int
    chunk_index: int
    law_name: str
    source_file: str


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _extract_article_number(header_line: str) -> str:
    m = _ARTICLE_NUM_RE.search(header_line)
    return m.group(1) if m else ""


def _extract_article_title(header_line: str, article_number: str) -> str:
    if not article_number:
        return ""
    idx = header_line.lower().find(article_number.lower()) + len(article_number)
    return header_line[idx:].strip().lstrip(".").strip()


def _sliding_window(text: str, max_chars: int, overlap_chars: int) -> list[str]:
    chunks, start = [], 0
    while start < len(text):
        chunks.append(text[start : start + max_chars])
        start += max_chars - overlap_chars
    return chunks


def _split_by_paragraphs(
    article_text: str, max_chars: int, overlap_chars: int
) -> list[str]:
    header_line = article_text.split("\n")[0]
    parts = _PARA_SPLIT_RE.split(article_text)

    result: list[str] = []
    current = parts[0]  # Always starts with the article header

    for part in parts[1:]:
        if not part.strip():
            continue
        if len(current) + len(part) <= max_chars:
            current += part
        else:
            if current.strip():
                result.append(current.strip())
            candidate = header_line + "\n" + part
            if len(candidate) > max_chars:
                result.extend(_sliding_window(candidate, max_chars, overlap_chars))
                current = header_line + "\n"
            else:
                current = candidate

    if current.strip():
        result.append(current.strip())

    return result or [article_text]


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def chunk_by_article(
    text: str,
    law_name: str,
    source_file: str,
    max_chars: int = 800,
    overlap_chars: int = 80,
) -> list[ChunkMetadata]:
    """Split Albanian legal text into chunks by article boundary.

    Priority:
    1. Split on Article/Art. headers.
    2. If chunk > max_chars: split on paragraph markers (1., (a), etc.).
    3. If still > max_chars: sliding window with overlap.

    Short articles (<100 chars) are merged into the following article.
    """
    # Locate every article start position in the original text
    article_starts = [m.start() for m in _ARTICLE_SPLIT_RE.finditer(text)]

    if not article_starts:
        # No article markers — return the whole text as one chunk
        stripped = text.strip()
        if not stripped:
            return []
        return [
            ChunkMetadata(
                chunk_text=stripped,
                article_number="",
                article_title="",
                char_start=0,
                chunk_index=0,
                law_name=law_name,
                source_file=source_file,
            )
        ]

    # Build (char_start, article_text) segments
    segments: list[tuple[int, str]] = []
    for i, start in enumerate(article_starts):
        end = article_starts[i + 1] if i + 1 < len(article_starts) else len(text)
        segments.append((start, text[start:end]))

    # Merge short articles (<100 chars) into the next one
    merged: list[tuple[int, str]] = []
    i = 0
    while i < len(segments):
        pos, seg = segments[i]
        while len(seg.strip()) < 100 and i + 1 < len(segments):
            i += 1
            _, next_seg = segments[i]
            seg = seg + next_seg
        merged.append((pos, seg))
        i += 1

    chunks: list[ChunkMetadata] = []
    chunk_index = 0

    for char_start, article_text in merged:
        header_line = article_text.split("\n")[0].strip()
        article_number = _extract_article_number(header_line)
        article_title = _extract_article_title(header_line, article_number)

        if len(article_text) <= max_chars:
            sub_chunks = [article_text]
        else:
            sub_chunks = _split_by_paragraphs(article_text, max_chars, overlap_chars)

        for sub in sub_chunks:
            if not sub.strip():
                continue
            chunks.append(
                ChunkMetadata(
                    chunk_text=sub.strip(),
                    article_number=article_number,
                    article_title=article_title,
                    char_start=char_start,
                    chunk_index=chunk_index,
                    law_name=law_name,
                    source_file=source_file,
                )
            )
            chunk_index += 1

    return chunks


class EmbeddingService:
    def __init__(self):
        self._model = SentenceTransformer(settings.embedding_model)

    def embed(self, texts: list[str]) -> list[list[float]]:
        return self._model.encode(texts, convert_to_numpy=True).tolist()

    def embed_one(self, text: str) -> list[float]:
        return self._model.encode([text], convert_to_numpy=True)[0].tolist()
