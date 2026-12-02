"""Commit a page's records and continuation together before projecting Excel."""
import io
import json
import os
import re
from uuid import UUID

from openpyxl import Workbook

from .file_store import atomic_at, atomic_bytes, read_json, write_json
from .providers.registry import NAMES


def folder(root, item):
    return root / "acquisitions" / UUID(item["id"]).hex


def pages(root, item, provider):
    return [read_json(path) for path in sorted((folder(root, item) / provider).glob("page-*.json"))]


def commit(root, item, provider, sequence, cursor, next_cursor, rows, progress, terminal):
    path = folder(root, item) / provider / f"page-{sequence:010d}.json"
    if path.exists():
        raise RuntimeError("Checkpoint já consolidado.")
    write_json(path, {"cursor": cursor, "next": next_cursor, "records": rows, "progress": progress, "terminal": terminal})


def revise(root, item, provider, sequence, page):
    path = folder(root, item) / provider / f"page-{sequence:010d}.json"
    write_json(path, page)


def spreadsheet(title, headers, rows):
    from openpyxl.cell import WriteOnlyCell

    workbook = Workbook(write_only=True)
    sheet = workbook.create_sheet(title)
    sheet.append(headers)
    for row in rows:
        cells = []
        for value in row:
            if isinstance(value, (dict, list)):
                value = json.dumps(value, ensure_ascii=False)
            if isinstance(value, str):
                value = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]", "", value)
                cell = WriteOnlyCell(sheet, value=value[:32767])
                cell.data_type = "s"
                cells.append(cell)
            else:
                cells.append(value)
        sheet.append(cells)
    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def write_output(root, item, names, content):
    private = folder(root, item).joinpath(*names)
    atomic_bytes(private, content)
    target = item.get("destination")
    if not target:
        return
    from .exports import identity, slug

    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    descriptor = os.open(target["path"], flags)
    try:
        if identity(os.fstat(descriptor)) != target["identity"]:
            raise OSError("Pasta substituída.")
        research = item["createdAt"][:10] + "_" + slug(item["name"], item["id"])
        for name in ("Researches", research, *names[:-1]):
            try:
                os.mkdir(name, mode=0o700, dir_fd=descriptor)
            except FileExistsError:
                pass
            child = os.open(name, flags, dir_fd=descriptor)
            os.close(descriptor)
            descriptor = child
        atomic_at(descriptor, names[-1], content)
    finally:
        os.close(descriptor)


def project_provider(root, item, provider, rows):
    from .exports import workbook

    write_output(root, item, (NAMES[provider], "Resultados.xlsx"), workbook(item, provider, rows))


def project_reports(root, item):
    progress = item["progress"]
    headers = ("Fonte", "Estado", "Encontrados", "Recuperados", "Salvos", "Cobertura", "Limitações")
    rows = [(p, v["state"], v.get("found"), v.get("recovered"), v.get("saved"),
             v.get("acquisition"), v.get("limitations")) for p, v in progress.items()]
    write_output(root, item, ("ResumoPesquisa.xlsx",), spreadsheet("Resumo", headers, rows))
    headers = ("Pesquisa", "Rodada", "Fonte", "Equação original", "Equação adaptada", "Cursor",
               "Publicação", "Pendências", "Tentativas e limites", "Próxima tentativa", "Histórico")
    rows = [(item["id"], item.get("round", 1), p, item["genericExpression"], v["query"], v.get("next_cursor"),
             v.get("publication_filters"), v["state"], v.get("endpoints"), v.get("next_eligible_at"),
             item.get("round_history")) for p, v in progress.items()]
    write_output(root, item, ("ControleAquisicao.xlsx",), spreadsheet("Controle", headers, rows))
