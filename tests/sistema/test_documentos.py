"""Pasta de documentos: a mesma regra para extratos e faturas (nome padrão, repetidos, envios)."""

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from financas.core.documents import DocumentFolder, Kind
from financas.core.filecache import FileCache


@dataclass
class Doc:
    label: str
    issued: datetime | None
    file_name: str = ""


def _parse(path: Path, _issuer: str) -> Doc:
    """Documento de teste: "DOC|<rótulo>|<emitido em>"."""
    _, label, issued = path.read_text(encoding="utf-8").split("|")
    return Doc(label, datetime.fromisoformat(issued) if issued else None)


@dataclass
class _Reader:
    id: str = "banco"


class _Readers:
    def identify(self, path: Path):
        return _Reader() if path.read_bytes().startswith(b"DOC") else None

    def require(self, path: Path):
        raise ValueError("não reconheci")


KIND = Kind(
    "extrato", _Readers(), label=lambda d: d.label, parse=_parse, issued=lambda d: d.issued, ext=".txt", magic=b"DOC"
)


def _folder(tmp_path: Path) -> DocumentFolder:
    return DocumentFolder(tmp_path, FileCache(), KIND)


def _put(tmp_path: Path, name: str, label: str, issued: str = "") -> Path:
    path = tmp_path / "banco" / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"DOC|{label}|{issued}", encoding="utf-8")
    return path


def test_loose_file_gets_the_standard_name(tmp_path):
    _put(tmp_path, "document.txt", "2026-12")
    scan = _folder(tmp_path).scan()
    assert [d.file_name for _, d in scan.documents] == ["banco_2026-12.txt"]
    assert sorted(p.name for p in (tmp_path / "banco").iterdir()) == ["banco_2026-12.txt"]


def test_identical_copy_is_removed_and_counts_once(tmp_path):
    _put(tmp_path, "banco_2026-12.txt", "2026-12", "2026-12-10T10:00")
    _put(tmp_path, "copia.txt", "2026-12", "2026-12-10T10:00")
    scan = _folder(tmp_path).scan()
    assert len(scan.documents) == 1
    assert sorted(p.name for p in (tmp_path / "banco").iterdir()) == ["banco_2026-12.txt"]


def test_the_latest_issued_wins_and_the_other_is_deleted(tmp_path):
    _put(tmp_path, "banco_2026-12.txt", "2026-12", "2026-12-10T10:00")
    _put(tmp_path, "novo.txt", "2026-12", "2026-12-14T09:00")
    scan = _folder(tmp_path).scan()
    assert [d.issued.day for _, d in scan.documents] == [14]
    names = sorted(p.name for p in (tmp_path / "banco").iterdir())
    assert names == ["banco_2026-12.txt"]


def test_an_older_copy_does_not_replace_the_current_one(tmp_path):
    _put(tmp_path, "banco_2026-12.txt", "2026-12", "2026-12-14T09:00")
    _put(tmp_path, "velho.txt", "2026-12", "2026-12-10T10:00")
    scan = _folder(tmp_path).scan()
    assert [d.issued.day for _, d in scan.documents] == [14]
    assert sorted(p.name for p in (tmp_path / "banco").iterdir()) == ["banco_2026-12.txt"]


def test_upload_goes_to_the_issuer_folder_and_replaces_the_old_one(tmp_path):
    folder = _folder(tmp_path)
    doc, replaced = folder.add(b"DOC|2026-12|2026-12-10T10:00")
    assert (doc.file_name, replaced) == ("banco_2026-12.txt", False)
    _, replaced = folder.add(b"DOC|2026-12|2026-12-14T09:00")
    assert replaced
    assert sorted(p.name for p in (tmp_path / "banco").iterdir()) == ["banco_2026-12.txt"]
    assert _parse(tmp_path / "banco" / "banco_2026-12.txt", "banco").issued.day == 14
