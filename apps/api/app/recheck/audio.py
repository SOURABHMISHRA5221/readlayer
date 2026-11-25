"""A reader's voice note, checked before it reaches the model (pure apart from reading the body).

The audio arrives as the raw request body (not multipart: Starlette spools uploads over 1 MB to
a temp file, and the audio must never be stored). It is read in chunks into memory, refused past
the size cap, and its format is taken from its first bytes, not from the header alone.
"""

from collections.abc import AsyncIterator

ALLOWED = {
    "audio/webm": "audio/webm",
    "audio/ogg": "audio/ogg",
    "audio/mp4": "audio/mp4",
    "audio/x-m4a": "audio/mp4",
    "audio/m4a": "audio/mp4",
    "audio/aac": "audio/mp4",
    "audio/mpeg": "audio/mpeg",
    "audio/mp3": "audio/mpeg",
    "audio/wav": "audio/wav",
    "audio/x-wav": "audio/wav",
    "audio/wave": "audio/wav",
}
MIN_BYTES = 512  # shorter than any real recording of a word


class AudioRejected(Exception):
    def __init__(self, status: int, code: str, message: str) -> None:
        super().__init__(code)
        self.status, self.code, self.message = status, code, message


UNSUPPORTED = AudioRejected(415, "voice_format", "That recording format isn't supported.")


def declared_mime(content_type: str) -> str:
    """`audio/webm;codecs=opus` -> `audio/webm`. Raises AudioRejected outside the allowlist."""
    base = content_type.split(";", 1)[0].strip().lower()
    if base not in ALLOWED:
        raise UNSUPPORTED
    return ALLOWED[base]


async def read_limited(chunks: AsyncIterator[bytes], limit: int) -> bytes:
    buf = bytearray()
    async for chunk in chunks:
        buf += chunk
        if len(buf) > limit:
            raise AudioRejected(413, "voice_too_long", "That note is too long. Keep it under 90 s.")
    if len(buf) < MIN_BYTES:
        raise AudioRejected(422, "voice_empty", "Didn't catch anything. Try again, or type.")
    return bytes(buf)


def sniff(data: bytes, declared: str) -> str:
    """The format from the first bytes. A body that is no known audio format is refused."""
    head = data[:12]
    if head.startswith(b"\x1a\x45\xdf\xa3"):
        found = "audio/webm"
    elif head.startswith(b"OggS"):
        found = "audio/ogg"
    elif head[4:8] == b"ftyp":
        found = "audio/mp4"
    elif head.startswith(b"RIFF") and head[8:12] == b"WAVE":
        found = "audio/wav"
    elif head.startswith(b"ID3") or (len(head) > 1 and head[0] == 0xFF and head[1] & 0xE0 == 0xE0):
        found = "audio/mpeg"
    else:
        raise UNSUPPORTED
    # A browser may label opus-in-webm as ogg or the reverse; the bytes decide.
    return found if found != declared else declared
