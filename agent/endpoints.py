"""MCP destinations are operator configuration, never chat/model arguments."""
from urllib.parse import urlsplit


def mcp_endpoint(value):
    if not isinstance(value, str) or len(value) > 2048 or '\\' in value or any(
            ord(c) <= 32 or ord(c) >= 127 for c in value):
        raise ValueError('Endpoint MCP inválido.')
    url = urlsplit(value)
    port = url.port
    if (not url.hostname or url.username or url.password or url.query or url.fragment
            or url.path != '/mcp' or port == 0):
        raise ValueError('Endpoint MCP inválido.')
    local = url.hostname in {'localhost', '127.0.0.1', '::1'}
    if not ((url.scheme == 'http' and local) or (url.scheme == 'https' and not local)):
        raise ValueError('MCP requiere HTTPS; HTTP solo se permite en loopback.')
    return url
