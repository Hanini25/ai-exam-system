"""Module 19: Paper authenticity (QR code + content hash)."""
import hashlib
import io
import json
import secrets


def new_token() -> str:
    return secrets.token_urlsafe(18)


def content_hash(snapshot: dict) -> str:
    """SHA-256 of the paper's canonical content (header + questions in order).

    Any change to a question, its marks or order after approval changes the hash,
    so the verify page can report 'modified after approval'.
    """
    canonical = {
        "subject": snapshot.get("subject_code"),
        "exam": snapshot.get("exam_name"),
        "set": snapshot.get("set_label"),
        "total": snapshot.get("total_marks"),
        "questions": [
            [q.get("section"), q.get("question_no"), q.get("question_id"), q.get("text"),
             q.get("marks"), q.get("options"), q.get("co_code")]
            for q in snapshot.get("questions", [])
        ],
    }
    raw = json.dumps(canonical, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def qr_png(data: str) -> bytes | None:
    """Return a PNG image of a QR code (None if the qrcode package is missing)."""
    try:
        import qrcode
    except ImportError:
        return None
    qr = qrcode.QRCode(box_size=6, border=2, error_correction=qrcode.constants.ERROR_CORRECT_M)
    qr.add_data(data)
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()
