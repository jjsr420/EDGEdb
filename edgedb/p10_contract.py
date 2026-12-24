"""Phase 10 (P10.1) versioned contract, structured errors, typed client, and bounded read-only MCP adapter."""
from .service import dispatch

SCHEMA_VERSION = 'edgedb.contract.1'
TRANSPORT_VERSION = 'edgedb.transport.1'
CAPABILITY_DESCRIPTOR_VERSION = 'edgedb.capabilities.1'

SUPPORTED_ACTIONS = (
    'capabilities',
    'catalogs',
    'evidence',
    'classifications',
    'repairs',
    'gameplay',
    'search',
    'inspect',
    'world',
    'impact',
    'structure',
    'bindings',
    'type',
    'variant',
    'uses',
    'usedBy',
    'paths',
)

SUPPORTED_BUILDS = (
    {'catalog': 'stock25', 'release': '2.5', 'build': '3.0.5813403'},
    {'catalog': 'stock251', 'release': '2.51', 'build': '3.0.5832351'},
)

ERROR_CODES = (
    'unknown_catalog',
    'unsupported_action',
    'unsupported_parameter',
    'invalid_parameter',
    'missing_required_parameter',
    'service_unavailable',
    'cancelled',
    'internal_error',
)


class ContractError(ValueError):
    """Structured contract error with a stable code and specific reason."""

    def __init__(self, code, message, *, action=None):
        super().__init__(message)
        self.code = code if code in ERROR_CODES else 'internal_error'
        self.message = str(message)
        self.action = action

    def to_dict(self):
        out = {'code': self.code, 'message': self.message}
        if self.action is not None:
            out['action'] = self.action
        return out


def _classify_error(exc, action):
    msg = str(exc)
    low = msg.lower()
    if isinstance(exc, ContractError):
        return exc
    if isinstance(exc, TimeoutError) or 'cancel' in low:
        return ContractError('cancelled', msg, action=action)
    if 'unknown catalog' in low:
        return ContractError('unknown_catalog', msg, action=action)
    if 'unsupported operation or parameter' in low:
        code = 'unsupported_parameter' if action in SUPPORTED_ACTIONS else 'unsupported_action'
        return ContractError(code, msg, action=action)
    if 'unsupported operation' in low:
        return ContractError('unsupported_action', msg, action=action)
    if 'unsupported' in low and 'parameter' in low:
        return ContractError('unsupported_parameter', msg, action=action)
    if 'expected ' in low or 'supply an exact' in low:
        return ContractError('missing_required_parameter', msg, action=action)
    if 'no catalogs' in low or 'unavailable' in low:
        return ContractError('service_unavailable', msg, action=action)
    if isinstance(exc, ValueError):
        return ContractError('invalid_parameter', msg, action=action)
    return ContractError('internal_error', msg, action=action)


def capabilities_descriptor(paths):
    """Return independently versioned contract, transport, and capability metadata."""
    return {
        'descriptorVersion': CAPABILITY_DESCRIPTOR_VERSION,
        'schemaVersion': SCHEMA_VERSION,
        'transportVersion': TRANSPORT_VERSION,
        'readOnly': True,
        'loopbackOnly': True,
        'supportsPagination': True,
        'supportsCancellation': True,
        'actions': list(SUPPORTED_ACTIONS),
        'errorCodes': list(ERROR_CODES),
        'supportedBuilds': list(SUPPORTED_BUILDS),
        'catalogsAvailable': sorted(paths.keys()) if paths else [],
        'runtimeClaimsMade': False,
    }


def dispatch_envelope(paths, action, params=None, *, cancelled=None):
    """Execute a contract call and return a versioned ok/error envelope."""
    args = dict(params or {})
    if cancelled is not None and callable(cancelled) and cancelled():
        err = ContractError('cancelled', 'Request was cancelled before execution.', action=action)
        return {
            'ok': False,
            'schemaVersion': SCHEMA_VERSION,
            'transportVersion': TRANSPORT_VERSION,
            'action': action,
            'error': err.to_dict(),
        }
    if not paths and action not in ('capabilities',):
        err = ContractError('service_unavailable', 'No catalogs are currently published or available.', action=action)
        return {
            'ok': False,
            'schemaVersion': SCHEMA_VERSION,
            'transportVersion': TRANSPORT_VERSION,
            'action': action,
            'error': err.to_dict(),
        }
    if action not in SUPPORTED_ACTIONS:
        err = ContractError(
            'unsupported_action',
            f"Unsupported action '{action}'. Valid actions: {', '.join(SUPPORTED_ACTIONS)}.",
            action=action,
        )
        return {
            'ok': False,
            'schemaVersion': SCHEMA_VERSION,
            'transportVersion': TRANSPORT_VERSION,
            'action': action,
            'error': err.to_dict(),
        }
    try:
        data = dispatch(paths, action, args, cancelled=cancelled)
        return {
            'ok': True,
            'schemaVersion': SCHEMA_VERSION,
            'transportVersion': TRANSPORT_VERSION,
            'action': action,
            'data': data,
        }
    except Exception as exc:
        err = _classify_error(exc, action)
        return {
            'ok': False,
            'schemaVersion': SCHEMA_VERSION,
            'transportVersion': TRANSPORT_VERSION,
            'action': action,
            'error': err.to_dict(),
        }


class EdgedbClient:
    """Typed local read-only client wrapping dispatch_envelope."""

    def __init__(self, paths):
        self._paths = paths

    def call(self, action, params=None, *, cancelled=None):
        return dispatch_envelope(self._paths, action, params, cancelled=cancelled)

    def capabilities(self):
        return self.call('capabilities')

    def search(self, catalog, q='', limit=20, scenario='', profile=''):
        params = {'catalog': catalog, 'q': q, 'limit': limit}
        if scenario:
            params['scenario'] = scenario
        if profile:
            params['profile'] = profile
        return self.call('search', params)

    def inspect(self, catalog, key, limit=50, scenario='', profile=''):
        params = {'catalog': catalog, 'key': key, 'limit': limit}
        if scenario:
            params['scenario'] = scenario
        if profile:
            params['profile'] = profile
        return self.call('inspect', params)

    def used_by(self, catalog, key, limit=50, cursor=0, scenario='', profile=''):
        params = {'catalog': catalog, 'key': key, 'limit': limit, 'cursor': cursor}
        if scenario:
            params['scenario'] = scenario
        if profile:
            params['profile'] = profile
        return self.call('usedBy', params)


# Bounded read-only MCP adapter mapping safe tool names to contract actions.
MCP_TOOLS = {
    'edgedb_capabilities': 'capabilities',
    'edgedb_catalogs': 'catalogs',
    'edgedb_search': 'search',
    'edgedb_inspect': 'inspect',
    'edgedb_uses': 'uses',
    'edgedb_used_by': 'usedBy',
}


def mcp_call(paths, tool_name, arguments=None, *, cancelled=None):
    """Execute a bounded read-only MCP tool request via the shared contract."""
    if tool_name not in MCP_TOOLS:
        err = ContractError(
            'unsupported_action',
            f"Unsupported MCP tool '{tool_name}'. Allowed read-only tools: {', '.join(sorted(MCP_TOOLS))}.",
            action=tool_name,
        )
        return {
            'ok': False,
            'schemaVersion': SCHEMA_VERSION,
            'transportVersion': TRANSPORT_VERSION,
            'tool': tool_name,
            'error': err.to_dict(),
        }
    action = MCP_TOOLS[tool_name]
    res = dispatch_envelope(paths, action, arguments, cancelled=cancelled)
    res['tool'] = tool_name
    return res
