"""Composite application engine: stage-3 course listing + stage-4 use cases.

既有 ``CourseEngine`` 不改动；这里以多重继承把它与阶段 4 的用例组合成同一个
事务内可用的引擎对象。
"""

from __future__ import annotations

from typing import Any

from .admin import AdminEngine
from .assignments import AssignmentEngine
from .courses import CourseEngine
from .documents import DocumentEngine
from .lectures import LectureEngine
from .management import ManagementEngine
from .qa import QaEngine
from .quiz import QuizEngine
from .rag import RagEngine
from .teaching import TeachingEngine


class AppEngine(
    CourseEngine,
    ManagementEngine,
    DocumentEngine,
    QaEngine,
    RagEngine,
    AdminEngine,
    TeachingEngine,
    QuizEngine,
    AssignmentEngine,
    LectureEngine,
):
    """One engine instance bound to one transaction."""

    def __init__(self, repository: Any, audit: Any = None, clock: Any = None) -> None:
        self.repository = repository
        self.audit = audit
        self.clock = clock
        self.gateway = None
        self.vector_store = None
        self.crypto = None
        self.settings = None
