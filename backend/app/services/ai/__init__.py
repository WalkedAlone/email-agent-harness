"""AI business capabilities (reference implementations migrated from the course pipeline).

Full product integration lands in P1/P2; these modules keep the prompt and parsing logic.
"""

from app.services.ai.digest import write_daily_digest
from app.services.ai.email_qa import answer_email_question
from app.services.ai.priority import classify_priority

__all__ = ["answer_email_question", "classify_priority", "write_daily_digest"]
