"""领域常量：状态、来源、参数默认值，与 SRS v1.0 / V-13 对齐。"""

DOC_STATUS = {
    "UPLOADED": "uploaded",
    "PROCESSING": "processing",
    "PROCESS_FAILED": "process_failed",
    "PENDING_REVIEW": "pending_review",
    "REJECTED": "rejected",
    "PUBLISHED": "published",
    "OFFLINE": "offline",
}

QA_STATUS = {
    "SUBMITTED": "submitted",
    "RETRIEVING": "retrieving",
    "ANSWERED": "answered",
    "REFUSED": "refused",
    "CORRECTING": "correcting",
    "CLOSED": "closed",
}

QA_SOURCE = {"GENERATED": "generated", "FAQ": "faq", "DEGRADED": "degraded"}

CORRECTION_STATUS = {
    "PENDING": "pending",
    "ACCEPTED": "accepted",
    "REJECTED": "rejected",
    "CLOSED": "closed",
}

DEFAULT_PARAMS = {
    "sim_threshold": {"value": 0.55, "type": "float", "status": "candidate"},
    "top_k": {"value": 5, "type": "int", "status": "candidate"},
    "daily_quota": {"value": 20, "type": "int", "status": "candidate"},
    "question_max_len": {"value": 1000, "type": "int", "status": "team_reviewed"},
    "chunk_size": {"value": 800, "type": "int", "status": "team_reviewed"},
    "chunk_min": {"value": 500, "type": "int", "status": "team_reviewed"},
    "chunk_overlap": {"value": 50, "type": "int", "status": "team_reviewed"},
    "hybrid_vector_weight": {"value": 0.6, "type": "float", "status": "team_reviewed"},
    "hybrid_bm25_weight": {"value": 0.4, "type": "float", "status": "team_reviewed"},
    "correction_window_days": {"value": 7, "type": "int", "status": "candidate"},
    "review_remind_hours": {"value": 72, "type": "int", "status": "candidate"},
}
