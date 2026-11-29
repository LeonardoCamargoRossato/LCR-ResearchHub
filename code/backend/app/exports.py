import csv
import io
import json
import os
import re
import shutil
import stat
import subprocess
from contextlib import contextmanager
from pathlib import Path
from uuid import UUID, uuid4

from fastapi import APIRouter, HTTPException
from fastapi.responses import Response
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from pydantic import BaseModel

from .connections import Provider
from .research import DATA, load, lock, records, save

router = APIRouter(prefix="/api")
FIELDS = dict(zip(
    """source_database source_collection source_record_id doi title authors author_ids orcid publication_year
    publication_date abstract author_keywords indexed_keywords keywords_plus affiliations institutions countries
    source_title document_type subject_areas language volume issue pages issn eissn isbn citation_count references
    funding open_access doi_url source_url retrieval_timestamp research_id""".split(),
    """Base científica|Coleção|Identificador original|DOI|Título|Autores|Identificadores dos autores|ORCID|Ano|
    Data de publicação|Resumo|Palavras-chave dos autores|Termos indexados|Keywords Plus|Afiliações|Instituições|
    Países|Veículo|Tipo de documento|Áreas científicas|Idioma|Volume|Número|Páginas|ISSN|ISSN eletrônico|ISBN|
    Citações na base de origem|Referências|Financiamento|Acesso aberto|Link DOI|Link original|Horário UTC da coleta|
    Identificador da pesquisa""".replace("\n", "").split("|"), strict=True))
NAMES = {"scopus": "Scopus", "wos": "WebOfScience"}
DESTINATIONS = {}


def cell_value(value):
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False)
    return value


def workbook(item, provider, output):
    book = Workbook()
    result = book.active
    result.title = "01 - Resultados"
    summary = book.create_sheet("02 - Metodologia")
    dictionary = book.create_sheet("03 - Dicionário de Dados")
    report = book.create_sheet("04 - Relatório de Coleta")
    extra = None
    progress = item["progress"][provider]
    unavailable = set(progress.get("unavailable", []))

    def add(sheet, row):
        nonlocal extra
        number = sheet.max_row + 1 if sheet["A1"].value is not None else 1
        for col, value in enumerate(row, 1):
            value = cell_value(value)
            if isinstance(value, str):
                if re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]", value):
                    value = json.dumps(value, ensure_ascii=True)
                # UTF-16 units matter to spreadsheet consumers.
                if len(value.encode("utf-16-le")) > 65534:
                    if extra is None:
                        extra = book.create_sheet("05 - Textos longos")
                        add(extra, ["Aba", "Linha", "Coluna", "Parte", "Conteúdo"])
                    for part, start in enumerate(range(0, len(value), 16000), 1):
                        add(extra, [sheet.title, number, col, part, value[start:start + 16000]])
                    value = f"Consulte 05 - Textos longos (linha {number}, coluna {col})"
            cell = sheet.cell(number, col, value)
            if isinstance(value, str):
                cell.data_type = "s"
                if sheet is result and tuple(FIELDS)[col-1] in {"doi_url", "source_url"}:
                    if value.startswith("https://") and len(value) <= 2048:
                        cell.hyperlink = value
            cell.alignment = Alignment(vertical="top", wrap_text=True)
            if number == 1:
                cell.fill = PatternFill("solid", fgColor="17365D")
                cell.font = Font(color="FFFFFF", bold=True)
            elif number % 2 == 0:
                cell.fill = PatternFill("solid", fgColor="EAF1FA")

    add(result, FIELDS)
    for record in output:
        add(result, (record.get(field) for field in FIELDS))
    add(summary, ["Campo", "Valor"])
    for field in ("id", "name", "methodology", "question", "keywords", "genericExpression", "scopusQuery", "webOfScienceQuery", "mode", "limit"):
        add(summary, [field, item[field]])
    add(summary, ["Equação executada", progress["query"]])
    add(summary, ["Coleção", progress["collection"]])
    add(dictionary, ["Campo", "Descrição", "Disponibilidade"])
    for field, label in FIELDS.items():
        add(dictionary, [field, label.strip(), "Ausente nos registros" if field in unavailable else "Presente"])
    add(report, ["Campo", "Valor"])
    for field, value in {**progress, "exported": len(output)}.items():
        add(report, [field, value])
    if extra:
        add(report, ["Textos longos", "O conteúdo integral está na aba 05, em partes ordenadas."])
    for sheet in book:
        sheet.freeze_panes = "A2"
        sheet.auto_filter.ref = sheet.dimensions
        for col in range(1, sheet.max_column + 1):
            width = 24 if sheet is result else 28 if col == 1 else 75
            if sheet is result and tuple(FIELDS)[col-1] in {"title", "abstract", "affiliations", "references"}:
                width = 65
            sheet.column_dimensions[get_column_letter(col)].width = width
    buffer = io.BytesIO()
    book.save(buffer)
    return buffer.getvalue()


def csv_bytes(output):
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer)
    writer.writerow(FIELDS)
    for record in output:
        row = [cell_value(record.get(field)) for field in FIELDS]
        writer.writerow("'" + value if isinstance(value, str) and (
            value.startswith(("\t", "\r", "\n")) or value.lstrip().startswith(("=", "+", "-", "@"))
        ) else value for value in row)
    return buffer.getvalue().encode("utf-8-sig")


class Destination(BaseModel):
    folder_id: UUID
    subfolder: bool = True
    remember: bool = False
    csv: bool = False


def identity(info):
    return [info.st_dev, info.st_ino]


def authorize(path):
    path = path.resolve(strict=True)
    if not path.is_dir() or not os.access(path, os.W_OK | os.X_OK):
        raise OSError()
    key = str(uuid4())
    DESTINATIONS[key] = (path, identity(path.stat()))
    return {"id": key, "path": str(path)}


@router.post("/storage/select-folder")
def select_folder():
    if not shutil.which("zenity"):
        raise HTTPException(501, "Instale Zenity ou use os downloads do navegador.")
    try:
        result = subprocess.run(["zenity", "--file-selection", "--directory",
                                 "--title=LCR Research Hub: escolher pasta"],
                                capture_output=True, text=True, timeout=300)
        if result.returncode == 1 and not result.stderr.strip():
            return {"cancelled": True}
        if result.returncode != 0 or not result.stdout.strip():
            raise OSError()
        return authorize(Path(result.stdout.rstrip("\n")))
    except (OSError, RuntimeError, subprocess.TimeoutExpired):
        raise HTTPException(409, "Seletor indisponível ou pasta sem permissão de escrita.") from None


@router.get("/storage/remembered-folder")
def remembered_folder():
    try:
        folder = json.loads((DATA / "destination.json").read_text())
        path = Path(folder["path"])
        if identity(path.stat()) == folder["identity"] and path.resolve() == path:
            return authorize(path)
    except (OSError, ValueError, KeyError, RuntimeError):
        pass
    return {}


@contextmanager
def destination(options, item):
    choice = DESTINATIONS.get(str(options.folder_id))
    if not choice:
        raise HTTPException(409, "Escolha a pasta novamente.")
    parent, expected = choice
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    fd = os.open(parent, flags)
    try:
        if identity(os.fstat(fd)) != expected:
            raise OSError()
        if options.remember:
            (DATA / "destination.json").write_text(json.dumps({"path": str(parent), "identity": expected}))
        if options.subfolder:
            title = re.sub(r"[^\w .-]", "_", item["name"]).strip(" .")[:45] or "Pesquisa"
            name = f'{item["createdAt"][:10]} - {title} - {uuid4().hex[:8]}'
            os.mkdir(name, mode=0o700, dir_fd=fd)
            child = os.open(name, flags, dir_fd=fd)
            try:
                yield parent / name, child
            finally:
                os.close(child)
        else:
            yield parent, fd
    finally:
        os.close(fd)


def publish_files(fd, files):
    temporary = []
    published = []
    try:
        for name, content in files.items():
            temp = ".lcr-" + uuid4().hex
            with os.fdopen(os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600, dir_fd=fd), "wb") as stream:
                temporary.append((temp, name))
                stream.write(content)
                stream.flush()
                os.fsync(stream.fileno())
        for temp, name in temporary:
            os.link(temp, name, src_dir_fd=fd, dst_dir_fd=fd, follow_symlinks=False)
            published.append(name)
        os.fsync(fd)
    except OSError:
        for name in published:
            os.unlink(name, dir_fd=fd)
        raise
    finally:
        for temp, _ in temporary:
            os.unlink(temp, dir_fd=fd)


def outputs(item):
    output = records.get(item["id"])
    if output is None:
        raise HTTPException(409, "Registros em memória indisponíveis. Verifique os arquivos já exportados.")
    return {p: rows for p, rows in output.items()
            if rows or item["progress"][p]["state"] == "Concluída"}


@router.post("/research/{research_id}/export")
def export(research_id: UUID, options: Destination):
    with lock:
        item = load(research_id)
        files = {}
        if item["id"] in records:
            for provider, rows in outputs(item).items():
                files[NAMES[provider] + ".xlsx"] = workbook(item, provider, rows)
                if options.csv:
                    files[NAMES[provider] + ".csv"] = csv_bytes(rows)
                item["progress"][provider]["exported"] = len(rows)
        else:
            for provider in item["sources"]:
                for extension in (("xlsx", "csv") if options.csv else ("xlsx",)):
                    name = NAMES[provider] + "." + extension
                    entry = last_export(item, name)
                    if entry:
                        files[name] = read_export(entry)
        if not files:
            raise HTTPException(409, "Nenhum resultado disponível para exportar.")
        try:
            with destination(options, item) as (path, fd):
                files["ResearchMetadata.json"] = json.dumps(
                    {**item, "exports": []}, ensure_ascii=False, indent=2
                ).encode()
                publish_files(fd, files)
                for filename in files:
                    file_info = os.stat(filename, dir_fd=fd, follow_symlinks=False)
                    item["exports"].append({"name": filename, "path": str(path / filename),
                                            "identity": identity(file_info), "id": str(uuid4())})
            save(item)
        except (OSError, RuntimeError):
            raise HTTPException(409, "Gravação recusada. Verifique permissões ou nomes existentes e tente outra pasta.") from None
        return item


def available(file):
    try:
        path = Path(file["path"])
        info = path.lstat()
        return path.resolve() == path and stat.S_ISREG(info.st_mode) and identity(info) == file["identity"]
    except (OSError, RuntimeError):
        return False


@router.get("/research/{research_id}/exports")
def list_exports(research_id: UUID):
    return [{**file, "available": available(file)} for file in load(research_id)["exports"]]


def generated(item, file_id):
    entry = next((file for file in item["exports"] if file["id"] == str(file_id) and available(file)), None)
    if entry is None:
        raise HTTPException(404, "Arquivo movido ou indisponível.")
    return Path(entry["path"])


def last_export(item, name):
    return next((f for f in reversed(item["exports"]) if f["name"] == name and available(f)), None)


def read_export(entry):
    try:
        with os.fdopen(os.open(entry["path"], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as stream:
            info = os.fstat(stream.fileno())
            if not stat.S_ISREG(info.st_mode) or identity(info) != entry["identity"]:
                raise OSError()
            return stream.read()
    except OSError:
        raise HTTPException(404, "Arquivo movido ou indisponível.") from None


@router.get("/research/{research_id}/download/{provider}/{fmt}")
def download(research_id: UUID, provider: Provider, fmt: str):
    item = load(research_id)
    if fmt not in {"xlsx", "csv"}:
        raise HTTPException(404, "Formato indisponível.")
    name = NAMES[provider] + "." + fmt
    if item["id"] in records and provider in outputs(item):
        output = outputs(item)[provider]
        content = workbook(item, provider, output) if fmt == "xlsx" else csv_bytes(output)
        with lock:
            current = load(research_id)
            current["progress"][provider]["exported"] = len(output)
            save(current)
    else:
        entry = last_export(item, name)
        if not entry:
            raise HTTPException(404, "Arquivo indisponível.")
        content = read_export(entry)
    mime = "text/csv; charset=utf-8" if fmt == "csv" else "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    return Response(content, media_type=mime, headers={"Content-Disposition": f'attachment; filename="{name}"'})


class OpenFile(BaseModel):
    file_id: UUID


def open_desktop(path):
    if not shutil.which("xdg-open") or not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
        raise HTTPException(501, "Abertura no ambiente gráfico indisponível.")
    try:
        subprocess.run(["xdg-open", str(path)], check=True, timeout=15, capture_output=True)
    except subprocess.TimeoutExpired:
        # Alguns aplicativos associados mantêm o processo lançador ativo.
        raise HTTPException(503, "O ambiente gráfico não confirmou a abertura.") from None
    except (OSError, subprocess.CalledProcessError):
        raise HTTPException(503, "O ambiente gráfico recusou a abertura.") from None
    return {"opened": True}


@router.post("/research/{research_id}/open-file")
def open_file(research_id: UUID, options: OpenFile):
    return open_desktop(generated(load(research_id), options.file_id))


@router.post("/research/{research_id}/open-folder")
def open_folder(research_id: UUID, options: OpenFile):
    return open_desktop(generated(load(research_id), options.file_id).parent)
