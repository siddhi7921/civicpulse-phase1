from pathlib import Path
import ast
import duckdb


REPO_ROOT = Path(__file__).resolve().parents[1]


def test_core_python_files_parse_cleanly() -> None:
    targets = [
        REPO_ROOT / "app.py",
        REPO_ROOT / "pipeline.py",
        REPO_ROOT / "scripts" / "generate_report_metrics.py",
    ]
    for path in targets:
        assert path.exists(), f"Missing expected file: {path}"
        source = path.read_text(encoding="utf-8")
        tree = ast.parse(source, filename=str(path))
        assert len(tree.body) > 0


def test_warehouse_sql_schemas_exist_and_non_empty() -> None:
    sql_dir = REPO_ROOT / "sql"
    sql_files = list(sql_dir.glob("*.sql"))
    assert len(sql_files) >= 1, "Expected at least one SQL schema file in sql/"
    for sql_file in sql_files:
        assert sql_file.read_text(encoding="utf-8").strip() != ""


def test_duckdb_runtime_available_in_ci() -> None:
    conn = duckdb.connect(":memory:")
    row = conn.execute("SELECT 4 AS urban_sla_hours, 24 AS rural_sla_hours").fetchone()
    conn.close()
    assert row == (4, 24)
