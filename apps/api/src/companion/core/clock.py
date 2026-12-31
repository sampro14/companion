from datetime import UTC, datetime
from typing import Annotated

from fastapi import Depends


def utc_now() -> datetime:
    return datetime.now(UTC)


# Injected rather than called inline so tests can freeze time.
Now = Annotated[datetime, Depends(utc_now)]
