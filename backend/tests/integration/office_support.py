"""Word y Excel de verdad, inventados y montados a mano (TEST-R006)."""

from __future__ import annotations

import io
from collections.abc import Mapping, Sequence
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

_OPEN = "http://schemas.openxmlformats.org"
_LINKS = f"{_OPEN}/officeDocument/2006/relationships"
_TYPE = "application/vnd.openxmlformats-officedocument"
_XML = '<?xml version="1.0" encoding="UTF-8"?>'
_WORD = " ".join(
    (
        f'xmlns:w="{_OPEN}/wordprocessingml/2006/main"',
        f'xmlns:r="{_LINKS}"',
        f'xmlns:wp="{_OPEN}/drawingml/2006/wordprocessingDrawing"',
        f'xmlns:a="{_OPEN}/drawingml/2006/main"',
        f'xmlns:pic="{_OPEN}/drawingml/2006/picture"',
    )
)
EXCEL = f'xmlns="{_OPEN}/spreadsheetml/2006/main" xmlns:r="{_LINKS}"'
_PHOTO_SIZE = 'cx="5400000" cy="4050000"'
# Lo unico que dicen los documentos que miran fuera.
INSIDE = "Apriete de la culata en tres fases"


def link(name: str, kind: str, target: str) -> str:
    """Lo que un documento une con otra de sus partes o, si es una direccion, con algo de fuera."""
    outside = ' TargetMode="External"' if "://" in target else ""
    return f'<Relationship Id="{name}" Type="{_LINKS}/{kind}" Target="{target}"{outside}/>'


def paragraph(text: str, font: str = "") -> str:
    style = f'<w:rPr><w:rFonts w:ascii="{font}" w:hAnsi="{font}"/></w:rPr>' if font else ""
    return f"<w:p><w:r>{style}<w:t>{text}</w:t></w:r></w:p>"


def picture(name: str, how: str = "embed") -> str:
    """`embed` si va dentro del documento, y `link` si esta fuera."""
    fill = f'<a:blip r:{how}="{name}"/><a:stretch><a:fillRect/></a:stretch>'
    shape = '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom>'
    drawing = (
        '<pic:pic><pic:nvPicPr><pic:cNvPr id="1" name="f"/><pic:cNvPicPr/></pic:nvPicPr>'
        f"<pic:blipFill>{fill}</pic:blipFill><pic:spPr><a:xfrm>"
        f'<a:off x="0" y="0"/><a:ext {_PHOTO_SIZE}/></a:xfrm>{shape}</pic:spPr></pic:pic>'
    )
    data = f'<a:graphicData uri="{_OPEN}/drawingml/2006/picture">{drawing}</a:graphicData>'
    inline = f'<wp:extent {_PHOTO_SIZE}/><wp:docPr id="1" name="f"/><a:graphic>{data}</a:graphic>'
    return f"<w:p><w:r><w:drawing><wp:inline>{inline}</wp:inline></w:drawing></w:r></w:p>"


def a_word(body: str, links: str = "", parts: Mapping[str, bytes | str] | None = None) -> bytes:
    document = f"{_XML}<w:document {_WORD}><w:body>{body}</w:body></w:document>"
    main = {"word/document.xml": document, "word/_rels/document.xml.rels": _links(links)}
    return _office(
        {"word/document.xml": f"{_TYPE}.wordprocessingml.document.main+xml"},
        {**main, **(parts or {})},
    )


def a_word_with_photos(texts: Sequence[str], photos: Sequence[bytes]) -> bytes:
    """Primero los textos y despues las fotos, una por parrafo."""
    names = [f"foto{number}" for number in range(len(photos))]
    body = "".join([*map(paragraph, texts), *map(picture, names)])
    links = "".join(link(name, "image", f"media/{name}.jpg") for name in names)
    media = {f"word/media/{name}.jpg": photo for name, photo in zip(names, photos, strict=True)}
    return a_word(body, links, media)


def cell(text: str) -> str:
    return f'<c t="inlineStr"><is><t>{text}</t></is></c>'


def a_table(rows: int, columns: int) -> str:
    """En cada celda, su fila y su columna."""
    lines = (
        "".join(cell(f"f{row}c{column}") for column in range(1, columns + 1))
        for row in range(1, rows + 1)
    )
    return "".join(f"<row>{line}</row>" for line in lines)


def an_excel(
    rows: str,
    before: str = "",
    after: str = "",
    book: str = "",
    links: str = "",
    parts: Mapping[str, bytes | str] | None = None,
) -> bytes:
    """Una sola hoja. `before` y `after` van delante y detras de sus datos."""
    sheet = f"{_XML}<worksheet {EXCEL}>{before}<sheetData>{rows}</sheetData>{after}</worksheet>"
    sheets = '<sheets><sheet name="Hoja" sheetId="1" r:id="hoja"/></sheets>'
    main = {
        "xl/workbook.xml": f"{_XML}<workbook {EXCEL}>{sheets}{book}</workbook>",
        "xl/_rels/workbook.xml.rels": _links(
            link("hoja", "worksheet", "worksheets/sheet1.xml") + links
        ),
        "xl/worksheets/sheet1.xml": sheet,
    }
    kind = f"{_TYPE}.spreadsheetml"
    types = {
        "xl/workbook.xml": f"{kind}.sheet.main+xml",
        "xl/worksheets/sheet1.xml": f"{kind}.worksheet+xml",
        "xl/externalLinks/externalLink1.xml": f"{kind}.externalLink+xml",
    }
    return _office(types, {**main, **(parts or {})})


def _links(links: str) -> str:
    space = f'xmlns="{_OPEN}/package/2006/relationships"'
    return f"{_XML}<Relationships {space}>{links}</Relationships>"


def _office(types: Mapping[str, str], parts: Mapping[str, bytes | str]) -> bytes:
    """La primera parte es la principal."""
    kinds = {"rels": "application/vnd.openxmlformats-package.relationships+xml"}
    kinds |= {"xml": "application/xml", "jpg": "image/jpeg"}
    listed = "".join(
        f'<Default Extension="{name}" ContentType="{kind}"/>' for name, kind in kinds.items()
    ) + "".join(
        f'<Override PartName="/{name}" ContentType="{kind}"/>' for name, kind in types.items()
    )
    content = io.BytesIO()
    with ZipFile(content, "w", ZIP_DEFLATED) as archive:
        space = f'xmlns="{_OPEN}/package/2006/content-types"'
        archive.writestr("[Content_Types].xml", f"{_XML}<Types {space}>{listed}</Types>")
        archive.writestr("_rels/.rels", _links(link("d", "officeDocument", next(iter(types)))))
        for name, part in parts.items():
            archive.writestr(name, part)
    return content.getvalue()


def field(order: str) -> str:
    """Un campo de Word que pide actualizarse al abrir el documento."""
    marks = (
        '<w:fldChar w:fldCharType="begin" w:dirty="true"/>',
        f'<w:instrText xml:space="preserve"> {order} </w:instrText>',
        '<w:fldChar w:fldCharType="separate"/>',
        "<w:t>previo</w:t>",
        '<w:fldChar w:fldCharType="end"/>',
    )
    return "<w:p>" + "".join(f"<w:r>{mark}</w:r>" for mark in marks) + "</w:p>"


def a_word_that_looks_outside(base: str) -> bytes:
    """Con todas las formas que tiene un Word de traer algo de fuera."""
    orders = (
        f'INCLUDETEXT "{base}/secreto.txt"',
        f'INCLUDETEXT "{base}/secreto.docx"',
        f'INCLUDEPICTURE "{base}/secreto.jpg" \\d',
        f'LINK Excel.Sheet.12 "{base}/secreto.xlsx" "Hoja!R1C1" \\a \\t',
    )
    pasted = '<w:altChunk r:id="trozo"/><w:subDoc r:id="parte"/>'
    body = "".join([*map(field, orders), picture("foto", "link"), pasted, paragraph(INSIDE)])
    links = link("foto", "image", f"{base}/secreto.jpg")
    links += link("trozo", "aFChunk", f"{base}/secreto.docx")
    links += link("parte", "subDocument", f"{base}/secreto.docx")
    links += link("ajustes", "settings", "settings.xml")
    template = '<w:attachedTemplate r:id="plantilla"/><w:updateFields w:val="true"/>'
    settings = {
        "word/settings.xml": f"{_XML}<w:settings {_WORD}>{template}</w:settings>",
        "word/_rels/settings.xml.rels": _links(
            link("plantilla", "attachedTemplate", f"{base}/secreto.docx")
        ),
    }
    return a_word(body, links, settings)


def an_excel_that_looks_outside(base: str) -> bytes:
    """Lo mismo, con formulas que piden calcularse al abrir el libro."""
    formulas = (
        "[1]Hoja!A1",
        f'WEBSERVICE("{base}/secreto.txt")',
        f'_xlfn.WEBSERVICE("{base}/secreto.txt")',
        f"'{base}/[secreto.xlsx]Hoja'!A1",
        f"INDIRECT(\"'{base}/secreto.xlsx'#$Hoja.A1\")",
    )
    rows = "".join(f'<row><c t="str"><f>{formula}</f></c></row>' for formula in formulas)
    names = '<sheetNames><sheetName val="Hoja"/></sheetNames>'
    outside = f'<externalBook r:id="libro">{names}</externalBook>'
    parts = {
        "xl/externalLinks/externalLink1.xml": (
            f"{_XML}<externalLink {EXCEL}>{outside}</externalLink>"
        ),
        "xl/externalLinks/_rels/externalLink1.xml.rels": _links(
            link("libro", "externalLinkPath", f"{base}/secreto.xlsx")
        ),
    }
    return an_excel(
        rows + f"<row>{cell(INSIDE)}</row>",
        book=(
            '<externalReferences><externalReference r:id="fuera"/></externalReferences>'
            '<calcPr fullCalcOnLoad="1"/>'
        ),
        links=link("fuera", "externalLink", "externalLinks/externalLink1.xml"),
        parts=parts,
    )


def running(name: str) -> list[str]:
    """Los programas en marcha con ese nombre. De los que ya han terminado no queda la orden."""
    orders = []
    for path in Path("/proc").glob("[0-9]*/cmdline"):
        try:
            orders.append(path.read_bytes().replace(b"\0", b" ").decode("utf-8", "replace"))
        except OSError:
            continue
    return [order for order in orders if name in order]
