import hashlib
from pathlib import Path
from typing import List, Optional

import fitz


def validate_downloaded_pdf(file_path: Path, expected_sha256: str) -> int:
    if not file_path.exists():
        raise FileNotFoundError(f"PDF file not found: {file_path}")

    data = file_path.read_bytes()
    if data[:5] != b"%PDF-":
        raise ValueError("Downloaded file does not have a valid PDF signature.")

    actual_sha = hashlib.sha256(data).hexdigest()
    if actual_sha.lower() != expected_sha256.lower():
        raise ValueError("Downloaded PDF checksum mismatch.")

    doc = fitz.open(file_path)
    try:
        if doc.is_encrypted:
            raise ValueError("Encrypted PDFs cannot be printed.")
        if doc.page_count < 1:
            raise ValueError("PDF has zero pages.")
        return doc.page_count
    finally:
        doc.close()


def resolve_page_numbers(
    selection_type: str, page_range: Optional[str], total_pages: int
) -> List[int]:
    if selection_type == "ALL" or not page_range:
        return list(range(1, total_pages + 1))

    selected: set[int] = set()
    for part_raw in page_range.split(","):
        part = part_raw.strip()
        if not part:
            continue
        if "-" in part:
            a, b = part.split("-", 1)
            start, end = int(a), int(b)
            if start < 1 or end > total_pages or start > end:
                raise ValueError(f"Page range '{part}' out of bounds (1-{total_pages}).")
            selected.update(range(start, end + 1))
        else:
            p = int(part)
            if p < 1 or p > total_pages:
                raise ValueError(f"Page {p} out of bounds (1-{total_pages}).")
            selected.add(p)
    if not selected:
        raise ValueError("No valid pages selected.")
    return sorted(selected)


def cleanup_temp_file(file_path: Optional[Path]) -> None:
    if file_path and file_path.exists():
        try:
            file_path.unlink()
        except OSError:
            pass
