"""Async retry decorator backed by tenacity."""
from __future__ import annotations

import asyncio
import functools
from typing import Callable, Tuple, Type

from tenacity import (
    AsyncRetrying,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)


def async_retry(
    *,
    attempts: int = 3,
    wait_min: float = 2.0,
    wait_max: float = 30.0,
    reraise: bool = True,
    exceptions: Tuple[Type[BaseException], ...] = (Exception,),
) -> Callable:
    """Decorator: retries an async function with exponential back-off."""

    def decorator(func: Callable) -> Callable:
        @functools.wraps(func)
        async def wrapper(*args, **kwargs):
            async for attempt in AsyncRetrying(
                stop=stop_after_attempt(attempts),
                wait=wait_exponential(min=wait_min, max=wait_max),
                retry=retry_if_exception_type(exceptions),
                reraise=reraise,
            ):
                with attempt:
                    return await func(*args, **kwargs)

        return wrapper

    return decorator
