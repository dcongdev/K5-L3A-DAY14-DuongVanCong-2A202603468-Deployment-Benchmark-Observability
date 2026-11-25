from datetime import datetime, timezone

from fastapi import HTTPException

from .config import settings
from .redis_client import r


PRICE_INPUT_PER_1K = 0.00015
PRICE_OUTPUT_PER_1K = 0.0006


def check_budget() -> str:
    day = datetime.now(timezone.utc).date().isoformat()
    key = f"agent:cost:daily:{day}"
    if float(r.get(key) or 0) >= settings.daily_budget_usd:
        raise HTTPException(status_code=402, detail="Daily budget exhausted")
    return key


def record_cost(key: str, input_tokens: int, output_tokens: int) -> float:
    cost = (input_tokens * PRICE_INPUT_PER_1K + output_tokens * PRICE_OUTPUT_PER_1K) / 1000
    with r.pipeline() as pipe:
        pipe.incrbyfloat(key, cost)
        pipe.expire(key, 172800)
        pipe.execute()
    return cost
