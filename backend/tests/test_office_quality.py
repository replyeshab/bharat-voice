from pathlib import Path
from zipfile import ZipFile

import pytest

from app.evaluation.office_quality import evaluate_office_documents


def _docx(path: Path, text: str) -> None:
    with ZipFile(path, "w") as archive:
        archive.writestr("[Content_Types].xml", "<Types/>")
        archive.writestr(
            "word/document.xml",
            '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
            f"<w:body><w:p><w:r><w:t>{text}</w:t></w:r></w:p></w:body></w:document>",
        )


def test_office_quality_scores_against_human_reference(tmp_path):
    path = tmp_path / "notes.docx"
    _docx(path, "A process is a program.")

    report = evaluate_office_documents(
        [{
            "filename": "notes.docx",
            "path": "notes.docx",
            "reference_text": "A process is a program.",
        }],
        root=tmp_path,
    )
    assert report["document_count"] == 1
    assert report["by_format"]["docx"]["mean_cer"] == 0.0
    assert report["by_format"]["docx"]["mean_wer"] == 0.0
    assert report["by_format"]["docx"]["mean_page_or_slide_markers"] == 1.0


def test_office_quality_rejects_path_outside_dataset_root(tmp_path):
    outside = tmp_path.parent / "outside.docx"
    _docx(outside, "private")
    with pytest.raises(ValueError, match="under the dataset root"):
        evaluate_office_documents(
            [{
                "filename": "outside.docx",
                "path": "../outside.docx",
                "reference_text": "private",
            }],
            root=tmp_path,
        )
