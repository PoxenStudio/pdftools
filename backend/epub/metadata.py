import html
import re
from dataclasses import dataclass
from pathlib import Path

from backend.pdf.loader import PdfLoader
from backend.service.options import ConvertOptions

XMP_FIELD = r"<{tag}[^>]*>(.*?)</{tag}>"
RDF_ITEM = re.compile(r"<rdf:li[^>]*>(.*?)</rdf:li>", re.DOTALL | re.IGNORECASE)
DATE_CLEAN = re.compile(r"^D:(\d{4})(\d{2})(\d{2})")
INVALID_XML = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]")


def clean_text(value: str) -> str:
    return INVALID_XML.sub("", value).strip()


@dataclass
class EpubMetadata:
    title: str
    author: str = ""
    publisher: str = ""
    date: str = ""
    description: str = ""
    language: str = "zh"
    source: str = "https://mybooks.top"
    contributor: str = "PoxenStudio"
    collection: str = "MyBooks"


def _xmp_text(xmp: str, tag: str) -> str:
    match = re.search(XMP_FIELD.format(tag=re.escape(tag)), xmp, re.DOTALL | re.IGNORECASE)
    if not match:
        return ""
    block = match.group(1)
    items = RDF_ITEM.findall(block)
    value = items[0] if items else block
    return html.unescape(re.sub(r"<[^>]+>", "", value)).strip()


def normalize_date(value: str) -> str:
    value = value.strip()
    match = DATE_CLEAN.match(value)
    if match:
        return f"{match.group(1)}-{match.group(2)}-{match.group(3)}"
    if len(value) >= 10 and value[4] == "-" and value[7] == "-":
        return value[:10]
    return value


def _pdf_metadata(loader: PdfLoader) -> dict[str, str]:
    info = loader.metadata()
    xmp = loader.xmp_metadata()
    return {
        "title": info.get("title", "") or _xmp_text(xmp, "dc:title"),
        "author": info.get("author", "") or _xmp_text(xmp, "dc:creator"),
        "publisher": _xmp_text(xmp, "dc:publisher"),
        "date": _xmp_text(xmp, "dc:date") or _xmp_text(xmp, "xmp:CreateDate") or info.get("creationDate", ""),
        "description": info.get("subject", "") or _xmp_text(xmp, "dc:description"),
    }


def _pick(explicit: str | None, fallback: str) -> str:
    if explicit is not None and explicit.strip():
        return explicit.strip()
    return fallback.strip()


def resolve_metadata(options: ConvertOptions, loader: PdfLoader) -> EpubMetadata:
    pdf_values = _pdf_metadata(loader)
    title = _pick(options.title, pdf_values["title"])
    return EpubMetadata(
        title=clean_text(title) or Path(options.input_path).stem,
        author=clean_text(_pick(options.author, pdf_values["author"])),
        publisher=clean_text(_pick(options.publisher, pdf_values["publisher"])),
        date=clean_text(normalize_date(_pick(options.date, pdf_values["date"]))),
        description=clean_text(_pick(options.description, pdf_values["description"])),
        language=options.lang or "zh",
        source="https://mybooks.top",
        contributor="PoxenStudio",
        collection="MyBooks",
    )
