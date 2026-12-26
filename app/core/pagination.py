from fastapi import HTTPException, status


def parse_cursor(cursor: str | None) -> int:
    """Parse a stringified integer offset cursor, returning 0 when omitted."""
    if cursor is None or cursor == "":
        return 0
    try:
        offset = int(cursor)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid cursor",
        )
    if offset < 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid cursor",
        )
    return offset


def build_next_cursor(offset: int, limit: int, fetched_count: int) -> str | None:
    """Return the next cursor string when more than `limit` items were fetched."""
    if fetched_count > limit:
        return str(offset + limit)
    return None
