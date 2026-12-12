"""A bounded delivery-repair acceptance contract.

A repair order may re-publish a fixed source submission without being forced to solve an
unrelated research gate.  Its acceptance is deliberately three semantic checks and an
independent review; ordinary research orders remain bound to their full expert gate.
"""

DELIVERY_REPAIR_EXIT_GATE = {
    'id': 'gate-delivery-repair',
    'items': (
        {
            'id': 'r1',
            'assert': 'The repaired delivery contains exactly the host-fixed source artifact set, with no invented, missing, or duplicated artifact paths.',
            'check_kind': 'manual',
            'source_doc': 'kernel/delivery_repair',
        },
        {
            'id': 'r2',
            'assert': 'Content outside the allowed repair scope is byte-identical to the host source snapshot; the report names that unchanged scope.',
            'check_kind': 'manual',
            'source_doc': 'kernel/delivery_repair',
        },
        {
            'id': 'r3',
            'assert': 'The specified repaired content and metadata satisfy the repair contract without changing unrelated technical conclusions.',
            'check_kind': 'manual',
            'source_doc': 'kernel/delivery_repair',
        },
    ),
}
