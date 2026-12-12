"""Passive provider counts, preserving each provider's query and counting semantics.

Protocols: https://fofa.info/api and https://developer.shodan.io/api.
FOFA's size is the total match count, not the requested page size. A one-row page
obtains that total; host details are discarded and this does not initiate scanning.
"""

import base64
from datetime import datetime, timezone

from plumb.adapters.external_http import (
    ExternalServiceError, endpoint, json_request, require_service,
)


class SearchCounts:
    def __init__(self, config, *, transport=json_request, now=None):
        self.config, self.transport = config, transport
        self.now = now or (lambda: datetime.now(timezone.utc).isoformat())

    def count(self, provider, query, *, authorized=False):
        if provider not in ('fofa', 'shodan'):
            raise ExternalServiceError('Count provider must be fofa or shodan.')
        if not isinstance(query, str) or not query.strip():
            raise ExternalServiceError('A nonempty provider-native search query is required.')
        service = require_service(self.config, provider, authorized)
        result = self._fofa(service, query) if provider == 'fofa' else self._shodan(service, query)
        return {**result, 'provider': provider, 'query': query, 'queried_at': self.now(),
                'observation': 'provider_index_count', 'deduplicated_across_providers': False,
                'limitations': ['Counts describe provider index matches, not verified vulnerable instances.',
                                'Provider counts overlap and must not be added together.']}

    def _fofa(self, service, query):
        base = endpoint(service.options, 'https://fofa.info',
                        ('https://fofa.info', 'https://en.fofa.info'))
        full = service.options.get('full', False)
        if type(full) is not bool:
            raise ExternalServiceError('FOFA full must be a boolean.')
        params = {'key': service.api_key(), 'qbase64': base64.b64encode(query.encode()).decode(),
                  'size': 1, 'page': 1, 'fields': 'ip', 'full': str(full).lower()}
        if service.options.get('email'):
            params['email'] = service.options['email']
        response = self.transport('GET', base + '/api/v1/search/all', params=params)
        if response.get('error') is not False:
            raise ExternalServiceError('FOFA rejected the query or credentials.')
        return {'count': _count(response, 'size'), 'source': base + '/api/v1/search/all',
                'unit': 'indexed_asset_records', 'timeframe': 'all_indexed_data' if full else 'past_year',
                'documentation': 'https://fofa.info/api'}

    def _shodan(self, service, query):
        base = endpoint(service.options, 'https://api.shodan.io', ('https://api.shodan.io',))
        response = self.transport('GET', base + '/shodan/host/count',
                                  params={'key': service.api_key(), 'query': query})
        if response.get('error'):
            raise ExternalServiceError('Shodan rejected the query or credentials.')
        return {'count': _count(response, 'total'), 'source': base + '/shodan/host/count',
                'unit': 'indexed_service_banners', 'timeframe': 'past_30_days',
                'documentation': 'https://developer.shodan.io/api'}


def _count(response, field):
    value = response.get(field)
    if type(value) is not int or value < 0:
        raise ExternalServiceError('The provider response lacks a valid total count.')
    return value
