import os
from pathlib import Path

try:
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

        # Database (PostgreSQL in prod; SQLite fallback handled in core/database.py)
        database_url: str = "sqlite:///./graphguard.db"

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

except ImportError:  # pragma: no cover - lightweight fallback
    class Settings:  # type: ignore[no-redef]
        """Environment-variable fallback when pydantic-settings is not installed."""

        def __init__(self) -> None:
            self.app_name: str = os.getenv("APP_NAME", "GraphGuard")
            self.app_env: str = os.getenv("APP_ENV", "development")
            self.debug: bool = os.getenv("DEBUG", "true").lower() == "true"
            self.data_raw_dir: Path = Path(os.getenv("DATA_RAW_DIR", "data/raw"))
            self.data_processed_dir: Path = Path(os.getenv("DATA_PROCESSED_DIR", "data/processed"))
            self.artifacts_dir: Path = Path(os.getenv("ARTIFACTS_DIR", "artifacts"))
            self.max_upload_size_mb: int = int(os.getenv("MAX_UPLOAD_SIZE_MB", "100"))
            self.database_url: str = os.getenv("DATABASE_URL", "sqlite:///./graphguard.db")
            self.neo4j_enabled: bool = os.getenv("NEO4J_ENABLED", "false").lower() == "true"
            self.neo4j_uri: str = os.getenv("NEO4J_URI", "bolt://localhost:7687")
            self.neo4j_user: str = os.getenv("NEO4J_USER", "neo4j")
            self.neo4j_password: str = os.getenv("NEO4J_PASSWORD", "")
            self.hybrid_weight_ml: float = float(os.getenv("HYBRID_WEIGHT_ML", "0.35"))
            self.hybrid_weight_gnn: float = float(os.getenv("HYBRID_WEIGHT_GNN", "0.30"))
            self.hybrid_weight_graph: float = float(os.getenv("HYBRID_WEIGHT_GRAPH", "0.15"))
            self.hybrid_weight_rule: float = float(os.getenv("HYBRID_WEIGHT_RULE", "0.20"))
            self.risk_threshold_medium: float = float(os.getenv("RISK_THRESHOLD_MEDIUM", "40.0"))
            self.risk_threshold_high: float = float(os.getenv("RISK_THRESHOLD_HIGH", "70.0"))


settings = Settings()
