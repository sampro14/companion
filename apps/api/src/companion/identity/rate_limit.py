import hashlib
import hmac
from datetime import datetime, timedelta
from ipaddress import IPv6Address, IPv6Network, ip_address

from fastapi import Request
from sqlalchemy import delete, func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from companion.core.config import Settings
from companion.core.errors import RateLimited
from companion.identity.models import SessionStart

WINDOW = timedelta(hours=1)


def client_address(request: Request, trusted_proxies: int) -> str:
    """The address our outermost trusted proxy saw.

    Each proxy appends the address that called it, so only the last `trusted_proxies` entries
    are reliable. Anything further left was sent by the caller and could be made up.
    """
    hops = [h.strip() for h in ",".join(request.headers.getlist("x-forwarded-for")).split(",")]
    hops = [h for h in hops if h]
    if trusted_proxies and len(hops) >= trusted_proxies:
        candidate = hops[-trusted_proxies]
    else:
        candidate = request.client.host if request.client else ""
    try:
        address = ip_address(candidate)
    except ValueError:
        return "unknown"
    if isinstance(address, IPv6Address):
        if address.ipv4_mapped:
            return str(address.ipv4_mapped)
        # One household or server usually controls a whole /64.
        return str(IPv6Network((address, 64), strict=False))
    return str(address)


async def check_new_session(
    db: AsyncSession, address: str, now: datetime, settings: Settings
) -> None:
    """Count this session start, or refuse it. The caller commits."""
    key = settings.secret_key.get_secret_value().encode()
    ip_hash = hmac.new(key, address.encode(), hashlib.sha256).hexdigest()
    # Without this lock, simultaneous requests could all pass the check together.
    await db.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:key, 0))"), {"key": ip_hash}
    )
    await db.execute(delete(SessionStart).where(SessionStart.created_at <= now - WINDOW))
    recent = await db.scalar(
        select(func.count()).select_from(SessionStart).where(SessionStart.ip_hash == ip_hash)
    )
    if (recent or 0) >= settings.sessions_per_hour_per_ip:
        raise RateLimited("Too many new demo sessions from your network. Try again in an hour.")
    db.add(SessionStart(ip_hash=ip_hash, created_at=now))
