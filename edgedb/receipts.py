"""Atomic receipt writes and read-only equality checks for evidence tools."""
from hashlib import sha256
from pathlib import Path
from uuid import uuid4


def sha256_file(path):
    path = Path(path)
    with path.open('rb') as stream:
        return sha256(stream.read()).hexdigest()


def sha256_large(path):
    path = Path(path)
    digest = sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1 << 20), b''):
            digest.update(block)
    return digest.hexdigest()


def save_receipt(path, data, check=False):
    """Write bytes atomically, or require the committed bytes to match exactly."""
    path = Path(path)
    blob = data.encode('utf-8') if isinstance(data, str) else bytes(data)
    if check:
        if not path.is_file() or path.read_bytes() != blob:
            raise ValueError('Receipt differs from recomputed evidence: ' + path.name +
                             '. Rebuild it without --check.')
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    stage = path.with_name('.' + path.name + '.' + uuid4().hex + '.tmp')
    try:
        stage.write_bytes(blob)
        stage.replace(path)
    finally:
        if stage.exists():
            stage.unlink()
    return True


def json_text(value, *, ensure_ascii=False):
    import json
    return json.dumps(value, ensure_ascii=ensure_ascii, indent=2) + '\n'
