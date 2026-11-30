from pathlib import Path
from tempfile import TemporaryDirectory
from app.exports.excel import export_results

def test_export_creates_xlsx_and_csv():
    with TemporaryDirectory() as directory:
        xlsx, csv_path = export_results(Path(directory), "scopus", [{"title": "=unsafe", "doi": "10.1/test"}], {"research_id": "r1"})
        assert xlsx.exists()
        assert csv_path.exists()
        assert "unsafe" in csv_path.read_text(encoding="utf-8-sig")
