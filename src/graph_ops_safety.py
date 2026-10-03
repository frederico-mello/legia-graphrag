"""
Salvaguarda de operacoes destrutivas no grafo (spec graph-ops-safety).

Toda operacao que remove nos com seus relacionamentos (`DETACH DELETE` ou
equivalente) deve evidenciar o antes e o depois por tipo de relacionamento e
falhar explicitamente quando houver perda, indicando a fase do pipeline que
recria os fios apagados.
"""

COUNT_RELATIONSHIPS_QUERY = """
MATCH ()-[r]->()
WITH type(r) AS rel_type, count(r) AS total
RETURN rel_type, total
ORDER BY rel_type
"""

RESTORE_PHASES = {
    "DISCUTE_SOBRE": ("semantic", "python main.py semantic"),
    "REGULAMENTA": ("semantic", "python main.py semantic"),
    "MENTIONS": ("semantic", "python main.py semantic"),
    "SIMILAR_TO": ("semantic", "python main.py semantic"),
    "HAS_ARTIGO": ("enrich", "python scripts/rerun_articles.py"),
    "APLICA_A": ("enrich", "python scripts/create_semantic_relationships.py"),
    "ALTERA": ("enrich", "python main.py enrich"),
    "REVOGA": ("enrich", "python main.py enrich"),
    "SUPERSEEDS": ("enrich", "python main.py enrich"),
    "RELATED_TO": ("enrich", "python main.py enrich"),
    "BELONGS_TO": ("migrate", "python main.py migrate"),
    "NEXT_CHUNK": ("migrate", "python main.py migrate"),
}

UNKNOWN_PHASE = ("desconhecida", "ver docs/graph-ops-safety.md")


class RelationshipLossError(RuntimeError):
    """Levantada quando uma operacao destrutiva reduziu contagens de fios."""

    def __init__(self, losses: dict):
        """
        Args:
            losses: {tipo: (antes, depois)} apenas dos tipos reduzidos.
        """
        self.losses = losses
        super().__init__(
            "Operacao destrutiva reduziu relacionamentos: "
            + ", ".join(
                f"{rel_type} {before} -> {after}"
                for rel_type, (before, after) in sorted(losses.items())
            )
        )


def count_relationships_by_type(driver) -> dict:
    """Contagem atual de relacionamentos por tipo, ordenada por tipo."""
    with driver.session() as session:
        return {
            record["rel_type"]: int(record["total"])
            for record in session.run(COUNT_RELATIONSHIPS_QUERY)
        }


def diff_relationship_counts(before: dict, after: dict) -> dict:
    """Tipos cuja contagem diminuiu, com (antes, depois)."""
    losses = {}
    for rel_type, before_count in before.items():
        after_count = after.get(rel_type, 0)
        if after_count < before_count:
            losses[rel_type] = (before_count, after_count)
    return losses


def _print_report(description: str, before: dict, after: dict, losses: dict) -> None:
    print(f"\n🛡️  Salvaguarda pós-operação destrutiva: {description}")
    print(f"  {'Tipo':<20} {'Antes':>10} {'Depois':>10} {'Diferença':>12}")
    for rel_type in sorted(set(before) | set(after)):
        before_count = before.get(rel_type, 0)
        after_count = after.get(rel_type, 0)
        delta = after_count - before_count
        marker = "  ⬇️" if delta < 0 else ""
        print(
            f"  {rel_type:<20} {before_count:>10} {after_count:>10} "
            f"{delta:>+12}{marker}"
        )

    if not losses:
        print("  ✅ Nenhum relacionamento destruído pela operação.")
        return

    print(f"\n❌ FALHA: {len(losses)} tipo(s) de relacionamento destruído(s):")
    for rel_type, (before_count, after_count) in sorted(losses.items()):
        lost = before_count - after_count
        print(
            f"  - {rel_type}: {before_count} → {after_count} "
            f"(perda de {lost})"
        )

    print("\n🔁 Fases do pipeline que recriam os fios perdidos:")
    for rel_type in sorted(losses):
        phase, command = RESTORE_PHASES.get(rel_type, UNKNOWN_PHASE)
        print(f"  - {rel_type}: fase `{phase}` → `{command}`")
    print(
        "\nO estado zerado NÃO é conclusão limpa: reexecute as fases acima "
        "antes de dar a operação por concluída."
    )


def destructive_guard(driver, description: str):
    """Context manager que envolve uma operação destrutiva no grafo.

    Conta relacionamentos por tipo antes e depois; se algum tipo diminuir,
    imprime o relatório completo e levanta ``RelationshipLossError``.

    Uso:
        with destructive_guard(driver, "DETACH DELETE de nós Artigo"):
            session.run("MATCH (a:Artigo) DETACH DELETE a")

    Se a operação envolvida levantar exceção, o relatório é impresso mesmo
    assim e a exceção original é propagada.
    """
    return _DestructiveGuard(driver, description)


class _DestructiveGuard:
    def __init__(self, driver, description: str):
        self.driver = driver
        self.description = description
        self.before: dict = {}
        self.after: dict = {}

    def __enter__(self) -> "_DestructiveGuard":
        self.before = count_relationships_by_type(self.driver)
        return self

    def __exit__(self, exc_type, exc_value, traceback) -> bool:
        self.after = count_relationships_by_type(self.driver)
        losses = diff_relationship_counts(self.before, self.after)
        _print_report(self.description, self.before, self.after, losses)

        if losses and exc_type is None:
            raise RelationshipLossError(losses)
        return False
