"""Carry original receipt metadata without recalculating append-only artifact bytes."""


def stored_digest(receipt):
    submission = receipt.get('submission', receipt)
    source = receipt.get('source_request') or {}
    source = source.get('source', source)
    digest = submission.get('sha256') or source.get('expected_sha256')
    return {'sha256': digest} if digest else {}
