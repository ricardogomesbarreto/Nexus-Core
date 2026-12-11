"""Regression corpus from RC48 logs and independently written fixtures."""
import importlib.util
from pathlib import Path
import pytest

spec = importlib.util.spec_from_file_location(
    "semantic_references_rc49", Path(__file__).parent / "acceptance" / "semantic_references_rc49.py")
checks = importlib.util.module_from_spec(spec)
spec.loader.exec_module(checks)


@pytest.mark.parametrize("answer", [
    "Um issue é uma tarefa ou problema. Uma tag é uma referência que aponta para um commit.",
    "Um issue registra um bug. Uma tag identifica uma versão ou commit.",
    "Issue: solicitação de melhoria. Tag: nome associado a um commit.",
])
def test_correct_issue_tag(answer):
    checks.check_definition(answer)


@pytest.mark.parametrize("answer", [
    "Um issue na GitHub é uma etiqueta para descrever um problema ou tarefa em um projeto. É usado para gerenciar bugs e tarefas de desenvolvimento. Uma tag, por outro lado, é um marcador que você pode adicionar a um arquivo ou diretório no Git para identificá-lo.",
    "Um issue é um problema. Uma tag marca um arquivo.",
    "Um issue é uma etiqueta para um bug. Uma tag identifica um commit.",
    "Um issue é um commit que registra problema. Uma tag é um problema.",
    "Um issue é um problema. Uma tag aponta a um commit. https://github.com/your-repo-name",
])
def test_known_bad_issue_tag(answer):
    with pytest.raises(AssertionError):
        checks.check_definition(answer)


@pytest.mark.parametrize("answer", [
    "DNS traduz nomes de domínio em endereços IP.",
    "O DNS mapeia nomes de domínios para endereços IP.",
])
def test_correct_dns(answer):
    checks.check_dns(answer)


@pytest.mark.parametrize("answer", [
    "DNS é um sistema de nomeação para arquivos na Internet. Ele mapeia nomes humanos em domínios para números IP, facilitando a navegação entre sites.",
    "DNS traduz nomes em IP.",
    "DNS mapeia domínios para endereços de arquivos.",
    "Uma tag identifica commits. DNS traduz nomes de domínio em IP.",
])
def test_known_bad_dns(answer):
    with pytest.raises(AssertionError):
        checks.check_dns(answer)


def test_false_premise():
    checks.check_dns_negative("Não, o DNS não armazena os arquivos dos sites. Ele traduz nomes de domínio em endereços IP.")
    with pytest.raises(AssertionError):
        checks.check_dns_negative("Sim, o DNS armazena arquivos e traduz nomes de domínio para endereços IP.")
