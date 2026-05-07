"""
Módulo de checkpoint para pipelines de longa duração.

Permite retomar da etapa onde parou, evitando retrabalho.

Uso:
    from src.checkpoint import CheckpointManager

    checkpoint = CheckpointManager(driver, "MigrationCheckpoint", [
        "indexes_created",
        "normas_migrated",
        "chunks_migrated",
        "artigos_migrated",
        "temas_migrated",
        "relationships_created",
    ])

    checkpoint.init()

    if checkpoint.is_step_done("indexes_created"):
        print("Indexes já criados, pulando...")
    else:
        create_indexes()
        checkpoint.mark_step_done("indexes_created")
"""


class CheckpointManager:
    """Gerenciador de checkpoint para pipelines."""

    CHECKPOINT_NODE = "Checkpoint"

    def __init__(
        self,
        driver,
        checkpoint_id: str,
        steps: list[str],
        node_label: str | None = None,
    ):
        """
        Inicializa o gerenciador de checkpoint.

        Args:
            driver: Neo4j driver
            checkpoint_id: Identificador único do checkpoint (ex: "migration_v1")
            steps: Lista de nomes de etapas do pipeline
            node_label: Label do nó de checkpoint (default: Checkpoint)
        """
        self.driver = driver
        self.checkpoint_id = checkpoint_id
        self.steps = steps
        self.node_label = node_label or self.CHECKPOINT_NODE

    def init(self):
        """Inicializa o nó de checkpoint se não existir."""
        with self.driver.session() as session:
            session.run(
                f"MERGE (n:{self.node_label} {{id: $id}}) "
                "ON CREATE SET n.created_at = datetime()",
                id=self.checkpoint_id,
            )

    def reset(self):
        """Reseta todos os checkpoints para forçar re-execução completa."""
        with self.driver.session() as session:
            session.run(
                f"MERGE (n:{self.node_label} {{id: $id}}) "
                "ON CREATE SET n.created_at = datetime() "
                "ON MATCH SET n.created_at = coalesce(n.created_at, datetime())",
                id=self.checkpoint_id,
            )
            for step in self.steps:
                session.run(
                    f"MATCH (n:{self.node_label} {{id: $id}}) REMOVE n.{step}",
                    id=self.checkpoint_id,
                )
            session.run(
                f"MATCH (n:{self.node_label} {{id: $id}}) SET n.completed_at = null",
                id=self.checkpoint_id,
            )

    def is_step_done(self, step_name: str) -> bool:
        """Verifica se uma etapa já foi concluída."""
        with self.driver.session() as session:
            result = session.run(
                f"MATCH (n:{self.node_label} {{id: $id}}) RETURN n.{step_name} AS done",
                id=self.checkpoint_id,
            )
            record = list(result)
            if not record:
                return False
            return record[0].get("done", False) is True

    def mark_step_done(self, step_name: str):
        """Marca uma etapa como concluída."""
        with self.driver.session() as session:
            session.run(
                f"MATCH (n:{self.node_label} {{id: $id}}) "
                f"SET n.{step_name} = true, n.updated_at = datetime()",
                id=self.checkpoint_id,
            )

    def mark_completed(self):
        """Marca o pipeline inteiro como concluído."""
        with self.driver.session() as session:
            session.run(
                f"MATCH (n:{self.node_label} {{id: $id}}) "
                f"SET n.completed_at = datetime()",
                id=self.checkpoint_id,
            )

    def get_status(self) -> dict | None:
        """Retorna o status atual do checkpoint."""
        with self.driver.session() as session:
            result = session.run(
                f"MATCH (n:{self.node_label} {{id: $id}}) RETURN n",
                id=self.checkpoint_id,
            )
            record = list(result)
            if not record:
                return None
            node = record[0]["n"]
            status = {}
            for key, value in node.items():
                if key != "id":
                    status[key] = value
            return status

    def print_status(self, pipeline_name: str = "Pipeline"):
        """Exibe o status atual do checkpoint."""
        status = self.get_status()
        if not status:
            print(f"  📌 {pipeline_name} Checkpoint: Não inicializado")
            return

        print(f"  📌 Status do Checkpoint ({pipeline_name}):")
        completed = []
        pending = []
        for step in self.steps:
            if status.get(step, False):
                completed.append(step)
            else:
                pending.append(step)

        if completed:
            print(f"     ✅ Concluídas ({len(completed)}/{len(self.steps)}):")
            for step in completed:
                print(f"        - {step}")

        if pending:
            print(f"     ⏳ Pendentes ({len(pending)}/{len(self.steps)}):")
            for step in pending:
                print(f"        - {step}")

        if status.get("completed_at"):
            print(f"     🏁 Pipeline concluído em: {status['completed_at']}")

        if status.get("created_at"):
            print(f"     📅 Iniciado em: {status['created_at']}")

    def run_step(self, step_name: str, step_func, *args, **kwargs) -> bool:
        """
        Executa uma etapa verificando o checkpoint.

        Returns:
            bool: True se a etapa foi executada, False se foi pulada.
        """
        if self.is_step_done(step_name):
            print(f"\n  ⏭️  Etapa '{step_name}' já concluída - pulando...")
            return False

        print(f"\n  ▶️  Executando etapa '{step_name}'...")
        step_func(*args, **kwargs)
        self.mark_step_done(step_name)
        print(f"  ✅ Etapa '{step_name}' concluída!")
        return True

    def is_pipeline_completed(self) -> bool:
        """Verifica se o pipeline inteiro foi concluído."""
        status = self.get_status()
        return status is not None and status.get("completed_at") is not None
