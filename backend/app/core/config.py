from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application configuration loaded from environment variables."""

    app_name: str = "GraphGuard"
    app_env: str = "development"
    debug: bool = True

    # Storage paths (relative to repo root by default)
    data_raw_dir: Path = Path("data/raw")
    data_processed_dir: Path = Path("data/processed")
    artifacts_dir: Path = Path("artifacts")

    # Upload validation
    max_upload_size_mb: int = 100

    # Database (activated in Phase 7)
    database_url: str = "postgresql+psycopg2://graphguard:graphguard_dev@localhost:5432/graphguard"

    # Optional Neo4j profile (Phase 10+)
    neo4j_enabled: bool = False
    neo4j_uri: str = "bolt://localhost:7687"
    neo4j_user: str = "neo4j"
    neo4j_password: str = ""

    # Hybrid Risk Engine experimental weights (must sum to 1.0)
    hybrid_weight_ml: float = 0.35
    hybrid_weight_gnn: float = 0.30
    hybrid_weight_graph: float = 0.15
    hybrid_weight_rule: float = 0.20

    # Risk tier thresholds on 0-100 composite score scale
    risk_threshold_medium: float = 40.0
    risk_threshold_high: float = 70.0

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()
