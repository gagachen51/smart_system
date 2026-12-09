"""应用配置（环境变量优先，避免额外配置框架依赖）。"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[3]

try:
    from dotenv import load_dotenv

    load_dotenv(ROOT_DIR / ".env")
except ImportError:
    pass


@dataclass(frozen=True)
class Settings:
    app_name: str = "课程智能问答与知识检索系统"
    api_prefix: str = "/api/v1"
    jwt_secret: str = os.getenv("JWT_SECRET", "dev-only-change-me")
    jwt_algorithm: str = "HS256"
    jwt_expire_hours: int = 24
    database_url: str = os.getenv("DATABASE_URL", f"sqlite:///{(ROOT_DIR / 'data' / 'app.db').as_posix()}")
    chroma_path: str = os.getenv("CHROMA_PATH", str(ROOT_DIR / "data" / "chroma"))
    chroma_collection: str = os.getenv("CHROMA_COLLECTION", "course_chunks")
    storage_dir: str = os.getenv("STORAGE_DIR", str(ROOT_DIR / "storage" / "documents"))
    cors_origins: tuple[str, ...] = (
        "http://127.0.0.1:8080",
        "http://localhost:8080",
    )


settings = Settings()
