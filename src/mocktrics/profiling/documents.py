"""Extract visible text in memory. Never render or execute embedded objects."""

from dataclasses import dataclass
from io import BytesIO
from xml.etree.ElementTree import ParseError
from zipfile import BadZipFile, ZipFile
from zlib import error as CompressionError

import pymupdf as pdf
from defusedxml.ElementTree import fromstring

MAX_BYTES = 5 * 1024 * 1024
MAX_PAGES = 20
WORD = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


class InvalidDocument(ValueError):
    pass


@dataclass(frozen=True)
class Document:
    text: str
    hidden: bool = False


def _reading_order(lines, midpoint):
    ordered = sorted(lines, key=lambda item: (item[1], item[0]))
    left = [line for line in ordered if line[2] <= midpoint]
    right = [line for line in ordered if line[0] >= midpoint]
    if min(len(left), len(right)) < 2:
        return ordered
    result, band = [], []
    for line in ordered:
        if line[0] < midpoint < line[2]:
            result.extend(sorted(band, key=lambda item: item[0] >= midpoint))
            result.append(line)
            band.clear()
        else:
            band.append(line)
    return result + sorted(band, key=lambda item: item[0] >= midpoint)


def _page(page):
    area = page.rect * page.derotation_matrix
    lines = []
    hidden = False
    blocks = page.get_text(
        "dict",
        clip=pdf.INFINITE_RECT(),
        flags=pdf.TEXTFLAGS_DICT & ~pdf.TEXT_PRESERVE_IMAGES & ~pdf.TEXT_MEDIABOX_CLIP,
    )["blocks"]
    for block in blocks:
        for line in block.get("lines", []):
            visible = []
            for span in line["spans"]:
                white = min(pdf.sRGB_to_rgb(span["color"])) >= 245
                if (
                    white
                    or span["size"] <= 2
                    or not span.get("alpha", 255)
                    or not area.intersects(span["bbox"])
                ):
                    hidden = True
                else:
                    visible.append(span["text"])
            if visible:
                x, y, end, _ = line["bbox"]
                lines.append((x, y, end, "".join(visible)))
    return Document(
        "\n".join(item[-1] for item in _reading_order(lines, area.width / 2)), hidden
    )


def _pdf(data):
    if not data.startswith(b"%PDF-"):
        raise InvalidDocument
    with pdf.open(stream=data, filetype="pdf") as file:
        if file.needs_pass or len(file) > MAX_PAGES:
            raise InvalidDocument
        pages = [_page(page) for page in file]
    return Document(
        "\n".join(page.text for page in pages), any(page.hidden for page in pages)
    )


def _docx(data):
    with ZipFile(BytesIO(data)) as archive:
        if sum(info.file_size for info in archive.infolist()) > 4 * MAX_BYTES:
            raise InvalidDocument
        if "docProps/app.xml" in archive.namelist():
            meta = fromstring(archive.read("docProps/app.xml"))
            if int(meta.findtext(".//{*}Pages", "0")) > MAX_PAGES:
                raise InvalidDocument
        root = fromstring(archive.read("word/document.xml"))
    breaks = sum(node.get(WORD + "type") == "page" for node in root.iter(WORD + "br"))
    if max(breaks, len(list(root.iter(WORD + "lastRenderedPageBreak")))) >= MAX_PAGES:
        raise InvalidDocument
    lines = []
    hidden = False
    for paragraph in root.iter(WORD + "p"):
        parts = []
        for run in paragraph.findall(".//" + WORD + "r"):
            color = run.find("./" + WORD + "rPr/" + WORD + "color")
            if run.find(".//" + WORD + "vanish") is not None or (
                color is not None and color.get(WORD + "val", "").lower() == "ffffff"
            ):
                hidden = True
                continue
            parts.extend(
                node.text or "" if node.tag == WORD + "t" else " "
                for node in run
                if node.tag != WORD + "rPr"
            )
        lines.append("".join(parts))
    return Document("\n".join(lines), hidden)


def extract(data: bytes, format_name: str) -> Document:
    if not 0 < len(data) <= MAX_BYTES or format_name not in {"pdf", "docx"}:
        raise InvalidDocument
    try:
        result = _pdf(data) if format_name == "pdf" else _docx(data)
    except (
        ValueError,
        RuntimeError,
        KeyError,
        IndexError,
        OverflowError,
        OSError,
        BadZipFile,
        ParseError,
        CompressionError,
        pdf.FileDataError,
    ) as error:
        raise InvalidDocument from error
    if not result.text.strip() or len(result.text) > 50000:
        raise InvalidDocument
    return result
