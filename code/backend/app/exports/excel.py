from pathlib import Path
import csv, json
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter

FIELDS = ["source_database","source_collection","source_record_id","doi","title","authors","author_ids","orcid","publication_year","publication_date","abstract","abstract_retrieval_endpoint","abstract_retrieval_status","abstract_retrieval_http_status","author_keywords","indexed_keywords","keywords_plus","affiliations","institutions","countries","source_title","document_type","subject_areas","language","volume","issue","pages","issn","eissn","isbn","citation_count","references","funding","open_access","doi_url","source_url","retrieval_timestamp","research_id"]

def safe_cell(value):
    if isinstance(value, str) and value.startswith(("=", "+", "-", "@")): return "'" + value
    return value

def export_results(folder: Path, provider: str, records: list[dict], metadata: dict):
    folder.mkdir(parents=True, exist_ok=True)
    filename = "Scopus" if provider == "scopus" else "WebOfScience"
    xlsx = folder / (filename + ".xlsx")
    csv_path = folder / (filename + ".csv")
    wb = Workbook()
    ws = wb.active; ws.title = "01 - Resultados"
    keys = FIELDS
    ws.append(keys)
    for cell in ws[1]:
        cell.font = Font(color="FFFFFF", bold=True)
        cell.fill = PatternFill("solid", fgColor="17365D")
    for index, record in enumerate(records, start=2):
        ws.append([safe_cell(record.get(key, "")) for key in keys])
        if index % 2 == 0:
            for cell in ws[index]: cell.fill = PatternFill("solid", fgColor="EAF2F8")
    ws.freeze_panes = "A2"; ws.auto_filter.ref = ws.dimensions
    for i in range(1, len(keys)+1): ws.column_dimensions[get_column_letter(i)].width = min(max(len(keys[i-1])+2, 14), 34)
    method = wb.create_sheet("02 - Metodologia")
    method.append(["campo","valor"])
    for key, value in metadata.items(): method.append([key, json.dumps(value, ensure_ascii=False) if isinstance(value, (list,dict)) else value])
    dictionary = wb.create_sheet("03 - Dicionário de Dados")
    dictionary.append(["campo","descrição"])
    for key in keys: dictionary.append([key, "Valor original normalizado da API oficial; célula vazia quando não disponibilizado pelo provedor."])
    report = wb.create_sheet("04 - Relatório de Coleta")
    report.append(["campo","valor"]); report.append(["registros_exportados", len(records)])
    wb.save(xlsx)
    with csv_path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=keys, extrasaction="ignore")
        writer.writeheader(); writer.writerows({key: safe_cell(record.get(key, "")) for key in keys} for record in records)
    return xlsx, csv_path
