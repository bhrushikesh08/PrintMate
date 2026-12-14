import hashlib
import math
import re
from dataclasses import dataclass
from typing import Any, Dict, List

import fitz  # PyMuPDF
from fastapi import HTTPException, status

from app.core.config import get_settings
from app.models.enums import PageSelectionType, PrintSides

PDF_MAGIC = b"%PDF-"


@dataclass
class PdfInspectionResult:
    file_size_bytes: int
    sha256_hash: str
    page_count: int
    metadata: Dict[str, Any]
    paper_dimensions: List[str]


def sanitize_filename(filename: str) -> str:
    base = filename.replace("\\", "/").split("/")[-1].strip()
    cleaned = re.sub(r"[^A-Za-z0-9._ -]", "_", base)
    return cleaned[:180] or "document.pdf"


def inspect_and_validate_pdf(data: bytes, filename: str) -> PdfInspectionResult:
    settings = get_settings()
    if not data:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file is empty.",
        )

    if len(data) > settings.max_upload_size_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File exceeds the maximum allowed size of {settings.MAX_UPLOAD_SIZE_MB} MB.",
        )

    if not filename.lower().endswith(".pdf") or not data[:5] == PDF_MAGIC:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid file format. Only valid PDF documents are accepted.",
        )

    sha256_hash = hashlib.sha256(data).hexdigest()

    try:
        doc = fitz.open(stream=data, filetype="pdf")
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Could not parse the PDF document. The file may be corrupted.",
        ) from exc

    try:
        if doc.is_encrypted:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Password-protected or encrypted PDFs cannot be printed automatically. Please upload an unlocked PDF.",
            )

        page_count = doc.page_count
        if page_count < 1:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="The uploaded PDF contains zero pages.",
            )

        if page_count > settings.MAX_PAGE_COUNT:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"PDF has {page_count} pages, exceeding the limit of {settings.MAX_PAGE_COUNT} pages.",
            )

        paper_dimensions: List[str] = []
        for idx in range(min(page_count, 5)):
            rect = doc[idx].rect
            w_mm = round(rect.width * 25.4 / 72.0)
            h_mm = round(rect.height * 25.4 / 72.0)
            paper_dimensions.append(f"{w_mm}x{h_mm}mm")

        raw_meta = doc.metadata or {}
        clean_meta = {
            "title": str(raw_meta.get("title") or "")[:200],
            "author": str(raw_meta.get("author") or "")[:200],
            "creator": str(raw_meta.get("creator") or "")[:200],
            "producer": str(raw_meta.get("producer") or "")[:200],
            "paper_dimensions": paper_dimensions,
        }
    finally:
        doc.close()

    return PdfInspectionResult(
        file_size_bytes=len(data),
        sha256_hash=sha256_hash,
        page_count=page_count,
        metadata=clean_meta,
        paper_dimensions=paper_dimensions,
    )


def parse_page_range(page_range: str | None, total_pages: int) -> List[int]:
    if not page_range or not page_range.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Custom page range is required when selecting custom pages.",
        )

    selected: set[int] = set()
    parts = [p.strip() for p in page_range.split(",") if p.strip()]
    if not parts:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Page range cannot be empty.",
        )

    for part in parts:
        if "-" in part:
            bounds = part.split("-")
            if len(bounds) != 2 or not bounds[0].isdigit() or not bounds[1].isdigit():
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Invalid page range segment '{part}'. Use formats like '1-3,5'.",
                )
            start, end = int(bounds[0]), int(bounds[1])
            if start < 1 or end > total_pages or start > end:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Page range '{part}' is out of bounds (1-{total_pages}).",
                )
            selected.update(range(start, end + 1))
        else:
            if not part.isdigit():
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Invalid page number '{part}'.",
                )
            page_num = int(part)
            if page_num < 1 or page_num > total_pages:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Page number {page_num} is out of bounds (1-{total_pages}).",
                )
            selected.add(page_num)

    return sorted(selected)


def calculate_estimated_sheets(
    total_pages: int,
    copies: int,
    sides: PrintSides,
    selection_type: PageSelectionType,
    page_range: str | None,
) -> int:
    if selection_type == PageSelectionType.ALL:
        pages_to_print = total_pages
    else:
        pages_to_print = len(parse_page_range(page_range, total_pages))

    if sides == PrintSides.DOUBLE:
        sheets_per_copy = math.ceil(pages_to_print / 2)
    else:
        sheets_per_copy = pages_to_print

    return sheets_per_copy * copies


def render_pdf_page_png(data: bytes, page_number: int, dpi: int = 130) -> bytes:
    try:
        doc = fitz.open(stream=data, filetype="pdf")
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unable to open PDF for preview.",
        ) from exc

    try:
        if page_number < 1 or page_number > doc.page_count:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Page {page_number} does not exist (1-{doc.page_count}).",
            )
        page = doc[page_number - 1]
        zoom = dpi / 72.0
        matrix = fitz.Matrix(zoom, zoom)
        pix = page.get_pixmap(matrix=matrix, alpha=False)
        return pix.tobytes("png")
    finally:
        doc.close()
