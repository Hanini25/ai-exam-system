"""Simple page/size pagination helper."""
from sqlalchemy.orm import Query


def paginate(query: Query, page: int, size: int, serialise) -> dict:
    page = max(1, page)
    size = max(1, min(size, 200))
    total = query.order_by(None).count()
    rows = query.offset((page - 1) * size).limit(size).all()
    return {"items": [serialise(r) for r in rows], "total": total, "page": page, "size": size,
            "pages": (total + size - 1) // size}
