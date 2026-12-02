import csv
import io
import gzip
import hashlib
import tempfile
from zipfile import ZIP_DEFLATED, ZipFile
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
from . import research
from .research import load, lock, records, save
from .providers.registry import NAMES, PROVIDERS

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
COMMON_FIELDS = """provider provider_record_id doi title authors affiliations publication_year publication_date
journal publisher abstract keywords document_type language citation_count references issn isbn url open_access
query_id retrieval_date""".split()
CSV_FIELDS = tuple(dict.fromkeys([*COMMON_FIELDS, *FIELDS, "abstract_origin", "record_retrieval_endpoint", "abstract_retrieval_endpoint", "metadata_provenance", "acquisition_status", "metadata_status", "missing_fields", "original_api_record", "original_api_details", "provider_fields"]))
ZIP_NAME = "Todos-os-CSVs.zip"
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
    columns = {**FIELDS, "publisher": "Editora", "license": "Licença", "missing_fields": "Campos ausentes",
               "metadata_status": "Estado dos detalhes", "metadata_provenance": "Proveniência",
               "original_api_record": "Registro original", "original_api_details": "Detalhes originais",
               "abstract_origin": "Origem do resumo", "abstract_retrieval_endpoint": "Endpoint do resumo"}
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
                if sheet is result and tuple(columns)[col-1] in {"doi_url", "source_url"}:
                    if value.startswith("https://") and len(value) <= 2048:
                        cell.hyperlink = value
            cell.alignment = Alignment(vertical="top", wrap_text=True)
            if number == 1:
                cell.fill = PatternFill("solid", fgColor="17365D")
                cell.font = Font(color="FFFFFF", bold=True)
            elif number % 2 == 0:
                cell.fill = PatternFill("solid", fgColor="EAF1FA")

    add(result, columns)
    for record in output:
        add(result, (record.get(field) for field in columns))
    add(summary, ["Campo", "Valor"])
    for field in ("id", "name", "methodology", "question", "keywords", "genericExpression", "scopusQuery", "webOfScienceQuery", "mode", "limit"):
        add(summary, [field, item[field]])
    add(summary, ["Equação executada", progress["query"]])
    add(summary, ["Coleção", progress["collection"]])
    add(dictionary, ["Campo", "Descrição", "Disponibilidade"])
    for field, label in columns.items():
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
            if sheet is result and tuple(columns)[col-1] in {"title", "abstract", "affiliations", "references"}:
                width = 65
            sheet.column_dimensions[get_column_letter(col)].width = width
    buffer = io.BytesIO()
    book.save(buffer)
    return buffer.getvalue()


def csv_bytes(output):
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer)
    writer.writerow(CSV_FIELDS)
    for record in output:
        date = record.get("publication_date")
        common = {**record, "provider_record_id": record.get("source_record_id"),
                  "journal": record.get("source_title"), "keywords": record.get("author_keywords") or record.get("indexed_keywords"),
                  "publication_year": record.get("publication_year") or (date[:4] if isinstance(date, str) and date[:4].isdigit() else None),
                  "url": record.get("source_url"), "query_id": record.get("equation_id", record.get("research_id")),
                  "retrieval_date": record.get("retrieval_timestamp"),
                  "provider_fields": {k: v for k, v in record.items() if k not in CSV_FIELDS and k != "equation_id"} or None}
        row = [cell_value(common.get(field)) for field in CSV_FIELDS]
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
        folder = json.loads((research.DATA / "destination.json").read_text())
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
            (research.DATA / "destination.json").write_text(json.dumps({"path": str(parent), "identity": expected}))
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
    if output is None and item.get("artifacts"):
        try:
            with gzip.open(run_path(item) / "records.json.gz", "rt", encoding="utf-8") as stream:
                output = json.load(stream)
        except (OSError, ValueError):
            raise HTTPException(404, "Registros locais indisponíveis.") from None
    if output is None:
        raise HTTPException(409, "Registros em memória indisponíveis. Verifique os arquivos já exportados.")
    return {p: rows for p, rows in output.items()
            if rows or item["progress"][p]["state"] == "Concluída"}


@router.post("/research/{research_id}/export")
def export(research_id: UUID, options: Destination):
    with lock:
        item = load(research_id)
        files = {}
        if item["id"] in records or item.get("artifacts"):
            for provider, rows in outputs(item).items():
                name = NAMES[provider] + ".xlsx"
                existing = last_export(item, name)
                files[name] = read_export(existing) if existing else workbook(item, provider, rows)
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
    if fmt == "csv" and name in item.get("artifacts", []):
        return run_download(item, name)
    if (item["id"] in records or item.get("artifacts")) and provider in outputs(item):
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


def run_path(item):
    identifier = UUID(item["id"]).hex
    if item.get("artifact_round") is not None:
        identifier += f"-round-{item['artifact_round']}"
    return research.DATA / "runs" / identifier


def slug(label, identifier):
    title = re.sub(r"[^\w.-]+", "-", label).strip(".-")[:60] or "Pesquisa"
    return f"{title}-{UUID(identifier).hex}"


def persist_run(item, collected):
    available = {provider: rows for provider, rows in collected.items()
                 if rows or item["progress"][provider]["state"] == "Concluída"}
    for provider, rows in available.items():
        item["progress"][provider]["exported"] = len(rows)
    if item.get("version") == "1.3.0":
        item["artifact_round"] = item["round"]
    path = run_path(item)
    path.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
    files = {}
    with tempfile.TemporaryDirectory(dir=path.parent, prefix=".lcr-") as temporary:
        staged = Path(temporary) / path.name
        staged.mkdir(mode=0o700)
        for provider, rows in available.items():
            name = NAMES[provider] + ".csv"
            files[name] = csv_bytes(rows)
        zipped = io.BytesIO()
        with ZipFile(zipped, "w", ZIP_DEFLATED) as archive:
            for name, content in files.items():
                archive.writestr(name, content)
        files[ZIP_NAME] = zipped.getvalue()
        if item.get("version") == "1.3.0":
            from .checkpoints import folder
            for name in ("ControleAquisicao.xlsx", "ResumoPesquisa.xlsx"):
                report = folder(research.DATA, item) / name
                if report.is_file():
                    files[name] = report.read_bytes()
        lines = ["Equação original", item["genericExpression"], ""]
        for provider, progress in item["progress"].items():
            lines.extend([f"{PROVIDERS[provider].name} · adaptador {progress['adapter_version']}",
                          progress["query"], *progress["limitations"], ""])
        files["equacoes-utilizadas.txt"] = "\n".join(lines).encode()
        files["relatorio-aquisicao.json"] = json.dumps(item["progress"], ensure_ascii=False, indent=2).encode()
        files["relatorio-tecnico.json"] = json.dumps({
            provider: {key: progress.get(key) for key in ("state", "limitations", "technical_error", "metadata_errors", "endpoints")}
            for provider, progress in item["progress"].items()
        }, ensure_ascii=False, indent=2).encode()
        descriptors = {name: {"sha256": hashlib.sha256(content).hexdigest(), "bytes": len(content)}
                       for name, content in files.items()}
        manifest = {key: item.get(key) for key in ("project_id", "question_id", "equation_id", "execution_id",
                                                  "retry_of", "version", "status", "startedAt", "finishedAt")}
        manifest.update(original=item["genericExpression"], selected=item["sources"],
                        consulted=[p for p, progress in item["progress"].items() if progress.get("consulted")],
                        mode=item["mode"], requested_limit={"test": 10, "custom": item["limit"]}.get(item["mode"]),
                        preserve_raw=item.get("preserve_raw", False), journal_articles_only=item.get("journal_articles_only", False),
                        retrieve_references=item.get("retrieve_references", False),
                        publication_start=item.get("publication_start"), publication_end=item.get("publication_end"),
                        journal_issn=item.get("journal_issn"), round_history=item.get("round_history", []),
                        providers=item["progress"], files=descriptors)
        files["manifest.json"] = json.dumps(manifest, ensure_ascii=False, indent=2).encode()
        fd = os.open(staged, os.O_RDONLY | os.O_DIRECTORY)
        try:
            publish_files(fd, {**files, "records.json.gz": gzip.compress(json.dumps(available, ensure_ascii=False).encode())})
        finally:
            os.close(fd)
        os.rename(staged, path)
    item["artifacts"] = list(files)


def run_download(item, name):
    if name not in item.get("artifacts", []):
        raise HTTPException(404, "Arquivo indisponível.")
    mime = {".csv": "text/csv; charset=utf-8", ".zip": "application/zip",
            ".json": "application/json", ".txt": "text/plain; charset=utf-8",
            ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"}
    try:
        content = (run_path(item) / name).read_bytes()
    except OSError:
        raise HTTPException(404, "Arquivo indisponível.") from None
    return Response(content, media_type=mime[Path(name).suffix],
                    headers={"Content-Disposition": f'attachment; filename="{name}"'})


@router.get("/research/{research_id}/artifacts/{name}")
def artifact(research_id: UUID, name: str):
    return run_download(load(research_id), name)


@router.post("/research/{research_id}/save-run")
def save_run(research_id: UUID, options: Destination):
    with lock:
        item = load(research_id)
        choice = DESTINATIONS.get(str(options.folder_id))
        if not choice:
            raise HTTPException(409, "Escolha a pasta novamente.")
        parent, expected = choice
        item["destination"] = {"path": str(parent), "identity": expected}
        if not item.get("artifacts"):
            raise HTTPException(409, "Aguarde o término da execução.")
        try:
            save_run_to_destination(item)
            if options.remember:
                (research.DATA / "destination.json").write_text(json.dumps(item["destination"]))
        except OSError:
            raise HTTPException(409, "Pasta indisponível ou execução já salva.") from None
        item.pop("storage_error", None)
        save(item)
        return item


def save_run_to_destination(item):
    choice = item["destination"]
    parent = Path(choice["path"])
    names = []
    if item.get("project_id"):
        names.extend([slug(item["project_name"], item["project_id"]),
                      slug(item["question_name"], item["question_id"])])
    names.extend([slug(item["name"], item.get("equation_id", item["id"])), f"Execucao-{UUID(item['id']).hex}"])
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    fd = os.open(parent, flags)
    staging = None
    try:
        if identity(os.fstat(fd)) != choice["identity"]:
            raise OSError("Pasta substituída.")
        for name in names[:-1]:
            try:
                os.mkdir(name, mode=0o700, dir_fd=fd)
            except FileExistsError:
                pass
            child = os.open(name, flags, dir_fd=fd)
            os.close(fd)
            fd = child
            parent /= name
        try:
            os.stat(names[-1], dir_fd=fd, follow_symlinks=False)
        except FileNotFoundError:
            pass
        else:
            raise FileExistsError()
        staging = ".lcr-" + uuid4().hex
        os.mkdir(staging, mode=0o700, dir_fd=fd)
        child = os.open(staging, flags, dir_fd=fd)
        try:
            files = {name: (run_path(item) / name).read_bytes() for name in item["artifacts"]}
            publish_files(child, files)
            entries = [{"name": name, "path": str(parent / names[-1] / name), "id": str(uuid4()),
                        "identity": identity(os.stat(name, dir_fd=child, follow_symlinks=False))} for name in files]
            os.rename(staging, names[-1], src_dir_fd=fd, dst_dir_fd=fd)
            staging = None
            item["exports"].extend(entries)
        finally:
            if staging:
                for name in os.listdir(child):
                    os.unlink(name, dir_fd=child)
            os.close(child)
    finally:
        if staging:
            os.rmdir(staging, dir_fd=fd)
        os.close(fd)
