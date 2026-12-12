"""Generated consumption fields; do not edit by hand."""

# Sources: actual app-server schema exports 0.161.0-provider-branch, 0.166.0-default.
# Regenerate with scripts/generate_app_server_protocol.py.

FIELD_PATHS = {'thread_id': (('threadId',),),
 'turn_id': (('turnId',), ('turn', 'id')),
 'usage_turn_id': (('turnId',),),
 'item_id': (('itemId',), ('item', 'id')),
 'turn': (('turn',),),
 'item': (('item',),),
 'items': (('turn', 'items'),)}

TOKEN_FIELDS = ('inputTokens', 'cachedInputTokens', 'outputTokens')

ITEM_COLLECTIONS = {'turn/started': 'items',
 'turn/completed': 'items',
 'item/started': 'item',
 'item/completed': 'item'}
