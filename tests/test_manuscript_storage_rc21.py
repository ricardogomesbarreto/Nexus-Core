from pathlib import Path

import pytest

from nexus.agent.manuscript import Manuscripts
from nexus.platforms.storage import version_inventory
from nexus.security.paths import PathSecurity


def test_manuscript_order_reference_and_no_overwrite(tmp_path):
    policy = PathSecurity()
    policy.home = tmp_path
    policy.protected_paths = []
    store = Manuscripts(policy)
    store.create("redes", "Redes de computadores", "livro")
    store.add("redes", 2, "Segundo", "Texto B")
    store.add("redes", 1, "Primeiro", "Texto A")
    store.reference("redes", 1, "Autor. Título. 2026.")
    output = Path(store.export("redes", "rascunho"))
    text = output.read_text()
    assert text.index("Texto A") < text.index("Texto B") < text.index("Autor. Título.")
    with pytest.raises(FileExistsError):
        store.add("redes", 1, "Outro", "Não sobrescrever")
    with pytest.raises(FileExistsError):
        store.export("redes", "rascunho")
    assert output.read_text() == text
    with pytest.raises(ValueError):
        store.create("../escape", "Outro", "livro")


def test_manuscript_refuses_symlink(tmp_path):
    policy = PathSecurity()
    policy.home = tmp_path
    policy.protected_paths = []
    store = Manuscripts(policy)
    outside = tmp_path / "outside"
    outside.mkdir()
    store.root.symlink_to(outside, target_is_directory=True)
    with pytest.raises(PermissionError):
        store.create("redes", "Livro", "livro")
    assert not list(outside.iterdir())


def test_storage_protects_current_previous_and_reports_candidates(tmp_path):
    versions = tmp_path / "versions"
    versions.mkdir()
    for version in ("v0.9.11", "v0.9.12", "v0.9.19.dev1", "v0.9.21rc4"):
        (versions / version).mkdir()
    (tmp_path / "current").symlink_to(versions / "v0.9.19.dev1")
    (tmp_path / "previous").symlink_to(versions / "v0.9.12")
    report = version_inventory(tmp_path, measure=lambda _: 100)
    assert report["candidate_bytes"] == 200
    assert {v["version"] for v in report["versions"] if v["status"] == "protected"} == {"v0.9.12", "v0.9.19.dev1"}
    (tmp_path / "previous").unlink()
    report = version_inventory(tmp_path, measure=lambda _: 100)
    assert report["candidate_bytes"] == 0 and report["blockers"]
    assert len(list(versions.iterdir())) == 4


def test_manuscript_preview_never_saves_and_flags_partial(tmp_path):
    from nexus.agent.manuscript import preview_section
    from nexus.models.contracts import ModelResponse
    class Provider:
        def generate(self, request):
            assert not request.json_mode
            return ModelResponse("Uma seção.", "test", True, 20, 10, truncated=True)
    result = preview_section("artigo", "Redes de computadores", Provider())
    assert result == {"text": "Uma seção.", "partial": True, "saved": False, "model": "test"}
    with pytest.raises(ValueError, match="incompleta"):
        preview_section("revisar", "Um curso.", Provider())


def test_conservative_revision_preserves_user_example_without_model():
    from nexus.agent.manuscript import preview_section
    from nexus.agent.writing import conservative_revision
    source = "É importante destacar que o curso possui 80 horas de duração."
    result = preview_section("revisar", source + "\n")
    assert result["text"] == "O curso possui 80 horas."
    assert result["model"] == "local-rule"
    assert not result["partial"] and not result["saved"]
    assert conservative_revision("O curso tem 80 horas.") is None
    assert conservative_revision("Amostra: Uso 2 exemplos.\nTexto: " + source) is None


def test_revision_rejection_has_safe_specific_reason():
    from nexus.agent.writing import RevisionRejected, validate_revision
    with pytest.raises(RevisionRejected) as error:
        validate_revision("O curso tem 80 horas.", "O curso tem 90 horas.")
    assert error.value.code == "protected_literals"
    assert "80" not in str(error.value) and "90" not in str(error.value)


def test_protected_revision_markers_restore_exact_literals():
    from nexus.agent.writing import protect_revision, restore_revision, RevisionRejected
    source = 'O curso tem 80 horas e custa 120,50 reais.'
    _, masked, mapping = protect_revision(source)
    assert list(mapping.values()) == ["80", "120,50"]
    assert "80" not in masked and "120,50" not in masked
    a, b = mapping
    assert restore_revision(source, f"O curso dura {a} horas e custa {b} reais.") == "O curso dura 80 horas e custa 120,50 reais."
    for invalid in (f"{b} horas e {a} reais.", f"{a} horas.", f"{a} {a} {b}", f"{a} {b} 90"):
        with pytest.raises(RevisionRejected):
            restore_revision(source, invalid)


def test_number_sentence_punctuation_is_not_part_of_literal():
    from nexus.agent.writing import validate_revision
    validate_revision("São 80.", "São 80!")
    with pytest.raises(ValueError):
        validate_revision("São 80.", "São 81.")


@pytest.mark.parametrize("source, expected", [
    ("O curso possui 80 horas de duração e tem como objetivo desenvolver conhecimentos práticos sobre redes de computadores.",
     "O curso possui 80 horas e busca desenvolver conhecimentos práticos sobre redes de computadores."),
    ("O curso possui 80 horas de duração, distribuídas em 20 aulas, com investimento de R$ 120,50.",
     "O curso possui 80 horas, distribuídas em 20 aulas, com investimento de R$ 120,50."),
    ('A expressão "tem como objetivo desenvolver" permanece literal. O curso possui 80 horas de duração.',
     'A expressão "tem como objetivo desenvolver" permanece literal. O curso possui 80 horas.'),
])
def test_conservative_revision_does_not_modify_protected_spans(source, expected):
    from nexus.agent.writing import conservative_revision, validate_revision, writing_request
    assert conservative_revision(source) == expected
    validate_revision(source, expected)
    assert writing_request("revisar", source).prompt == "Texto a revisar:\n" + source

def test_revision_finalization_rejects_echo_and_unsafe_wrappers():
    import json
    from nexus.agent.writing import finalize_revision, RevisionRejected
    source = "É importante destacar que o curso tem 80 horas."
    revised = "O curso tem 80 horas."
    assert finalize_revision(source, revised) == revised
    assert finalize_revision(source, json.dumps({"texto": revised})) == revised
    for candidate, code in (
        (source, "unchanged"),
        (json.dumps({"amostra_de_estilo": "", "texto": source}), "unchanged"),
        (json.dumps({"texto": "O curso tem 90 horas."}), "protected_literals"),
        (json.dumps({"texto": revised, "extra": "x"}), "invalid_format"),
        ("{invalid", "invalid_format"),
    ):
        with pytest.raises(RevisionRejected) as error:
            finalize_revision(source, candidate)
        assert error.value.code == code

