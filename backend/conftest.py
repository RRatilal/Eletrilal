"""Configuração do pytest para ignorar scripts ad-hoc e usar SQLite em testes sem MySQL."""
import os

os.environ.setdefault("DATABASE_URL", "sqlite:///:memory:")

collect_ignore = [
    "test_extractor.py",
    "test_pdf_labels.py",
    "test_pdf_rects.py",
    "test_dxf_parse.py",
]
