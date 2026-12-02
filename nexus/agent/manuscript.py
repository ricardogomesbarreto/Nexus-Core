"""Explicit local manuscript workspace; no model authority or automatic writes."""
import argparse
import json
import os
from pathlib import Path
import re
import sys

from nexus.models.contracts import ModelError, ModelProviderResourceError
from nexus.security.paths import PathSecurity
from nexus.tools.creative import _read_source, _write_new

MAX_SECTION = 64 * 1024
MAX_SECTIONS = 256
MAX_EXPORT = 8 * 1024 * 1024


def identifier(value):
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,47}", value):
        raise ValueError("Identificador inválido: use letras minúsculas, números e hífens.")
    return value


def directory(policy, parent, name):
    with policy.open_directory(parent) as (fd, _):
        try:
            os.mkdir(name, mode=0o700, dir_fd=fd)
        except FileExistsError:
            pass
    path = parent / name
    with policy.open_directory(path):
        pass
    return path


class Manuscripts:
    def __init__(self, policy=None):
        self.policy = policy or PathSecurity()
        self.root = self.policy.home / "Nexus-Manuscripts"

    def project(self, project):
        return self.root / identifier(project)

    def create(self, project, title, kind):
        if not title.strip() or len(title) > 200 or "\n" in title or kind not in ("artigo", "livro", "relatorio"):
            raise ValueError("Título ou tipo inválido.")
        identifier(project)
        directory(self.policy, self.policy.home, self.root.name)
        path = directory(self.policy, self.root, project)
        return _write_new(self.policy, str(path / "project.json"),
                          json.dumps({"title": title, "kind": kind}, ensure_ascii=False).encode())

    def metadata(self, project):
        return json.loads(_read_source(self.policy, str(self.project(project) / "project.json"), 4096))

    def add(self, project, number, title, text):
        self.metadata(project)
        if not 1 <= number <= MAX_SECTIONS or not title.strip() or "\n" in title or len(title) > 200:
            raise ValueError("Número ou título de seção inválido.")
        data = ("## " + title + "\n\n" + text.strip() + "\n").encode()
        if not text.strip() or len(data) > MAX_SECTION:
            raise ValueError("Seção vazia ou maior que 64 KiB.")
        return _write_new(self.policy, str(self.project(project) / f"section-{number:03d}.md"), data)

    def reference(self, project, number, text):
        self.metadata(project)
        if not 1 <= number <= MAX_SECTIONS or not text.strip() or len(text.encode()) > 4096:
            raise ValueError("Referência inválida.")
        # User-supplied citation text only, no fabricated metadata or lookup.
        return _write_new(self.policy, str(self.project(project) / f"ref-{number:03d}.txt"),
                          text.strip().encode())

    def export(self, project, name):
        metadata = self.metadata(project)
        path = self.project(project)
        output = bytearray(("# " + metadata["title"] + "\n\n").encode())
        with self.policy.open_directory(path) as (fd, _):
            files = sorted(os.listdir(fd))
        sections = [x for x in files if re.fullmatch(r"section-\d{3}\.md", x)]
        if not sections or len(sections) > MAX_SECTIONS:
            raise ValueError("Projeto sem seções ou com seções demais.")
        references = [x for x in files if re.fullmatch(r"ref-\d{3}\.txt", x)]
        if len(references) > MAX_SECTIONS:
            raise ValueError("Referências demais.")
        for index, filename in enumerate(sections + references):
            if references and index == len(sections):
                output.extend(b"\n## Referencias fornecidas pelo autor\n\n")
            limit = MAX_SECTION if index < len(sections) else 4096
            output.extend(_read_source(self.policy, str(path / filename), limit))
            output.extend(b"\n\n")
            if len(output) > MAX_EXPORT:
                raise ValueError("Exportação excede 8 MiB.")
        return _write_new(self.policy, str(path / (identifier(name) + ".md")), bytes(output))


def preview_section(kind, material, provider=None, *, model_only=False):
    """Generate one bounded section for explicit human review; never save it."""
    from time import monotonic
    from nexus.agent.writing import writing_request, complete_revision, complete_draft, conservative_revision
    from nexus.models.contracts import ModelResponse
    request = writing_request(kind, material.strip())
    if kind == "revisar" and provider is None and not model_only:
        local = conservative_revision(material)
        if local is not None:
            return {"text": local, "partial": False, "saved": False,
                    "model": "local-rule", "method": "conservative_revision"}
    if provider is None:
        from nexus.config.settings import settings
        from nexus.models.ollama_provider import OllamaProvider
        from nexus.models.ollama_transport import OllamaTransport
        from nexus.models.resource_budget import ResourceBudget
        provider = OllamaProvider(model=settings.local_model_name,
                                  transport=OllamaTransport(base_url=settings.local_model_base_url))
        provider.resource_budget = ResourceBudget.detect()
    started = monotonic()
    result = provider.generate(request)
    if not isinstance(result, ModelResponse) or not result.done or not result.content.strip():
        raise ValueError("Resposta inválida.")
    if kind == "revisar":
        text, result, attempts = complete_revision(material, request, result, provider.generate, started=started)
        return {"text": text, "partial": False, "saved": False,
                "model": result.model, "attempts": attempts}
    else:
        result, _ = complete_draft(request, result, provider.generate, started=started)
        text = result.content
    return {"text": text, "partial": result.truncated,
            "saved": False, "model": result.model}


def main():
    parser = argparse.ArgumentParser(description="Área local de manuscritos; não sobrescreve arquivos.")
    actions = parser.add_subparsers(dest="action", required=True)
    create = actions.add_parser("create")
    create.add_argument("project")
    create.add_argument("kind", choices=("artigo", "livro", "relatorio"))
    create.add_argument("title")
    add = actions.add_parser("add")
    add.add_argument("project")
    add.add_argument("number", type=int)
    add.add_argument("title")
    ref = actions.add_parser("reference")
    ref.add_argument("project")
    ref.add_argument("number", type=int)
    preview = actions.add_parser("preview")
    preview.add_argument("kind", choices=("artigo", "livro", "capitulo", "relatorio", "revisar"))
    preview.add_argument("--model-only", action="store_true", help="Testar o modelo sem aplicar regras locais.")
    export = actions.add_parser("export")
    export.add_argument("project")
    export.add_argument("name")
    args = parser.parse_args()
    try:
        if args.action == "preview":
            raw = sys.stdin.buffer.read(2401)
            if len(raw) > 2400:
                raise ValueError("Contexto grande demais.")
            print(json.dumps(preview_section(args.kind, raw.decode("utf-8"), model_only=args.model_only), ensure_ascii=False))
            return
        store = Manuscripts()
        if args.action == "create":
            result = store.create(args.project, args.title, args.kind)
        elif args.action in ("add", "reference"):
            limit = MAX_SECTION if args.action == "add" else 4096
            raw = sys.stdin.buffer.read(limit + 1)
            if len(raw) > limit:
                raise ValueError("Entrada grande demais.")
            text = raw.decode("utf-8")
            result = (store.add(args.project, args.number, args.title, text)
                      if args.action == "add" else store.reference(args.project, args.number, text))
        else:
            result = store.export(args.project, args.name)
        print(json.dumps({"path": result}, ensure_ascii=False))
    except ValueError as exc:
        from nexus.agent.writing import RevisionRejected
        if isinstance(exc, RevisionRejected):
            report = {"status": "rejected", "reason": exc.code, "saved": False, "original_preserved": True}
            if exc.code == "retry_memory":
                from nexus.models.resource_budget import ResourceBudget
                report["available_ram_mib"] = ResourceBudget.available_now_mib()
                report["message"] = str(exc)
            parser.exit(1, json.dumps(report, ensure_ascii=False) + "\n")
        if args.action == "preview" and args.kind == "revisar":
            parser.exit(1, "Revisão não concluída: verifique contexto, elementos protegidos ou truncamento. Original preservado.\n")
        parser.exit(1, "Operação não concluída: ValueError\n")
    except ModelProviderResourceError:
        from nexus.models.resource_budget import ResourceBudget
        report = {"status": "rejected", "reason": "insufficient_memory", "saved": False,
                  "available_ram_mib": ResourceBudget.available_now_mib(),
                  "message": "Memória insuficiente para iniciar a inferência com segurança. Libere RAM."}
        if args.action == "preview" and args.kind == "revisar":
            report["original_preserved"] = True
        parser.exit(1, json.dumps(report, ensure_ascii=False) + "\n")
    except (OSError, ModelError) as exc:
        parser.exit(1, "Operação não concluída: " + type(exc).__name__ + "\n")


if __name__ == "__main__":
    main()
