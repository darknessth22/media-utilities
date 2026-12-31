"""QR modules for the QR Generator tool (called from MainActivity "qr_matrix")."""
import segno
from segno import DataOverflowError


def matrix(text, error="m"):
    """Rows of '0'/'1' joined by newlines, no quiet zone; "" when the text is too long.

    Always a full QR code (never Micro QR), error level exactly as asked (M, Q or H),
    UTF-8 when the text isn't Latin-1, so every phone camera can read it.
    """
    try:
        qr = segno.make_qr(text, error=error, boost_error=False)
    except DataOverflowError:
        return ""
    return "\n".join("".join("1" if m else "0" for m in row) for row in qr.matrix)
