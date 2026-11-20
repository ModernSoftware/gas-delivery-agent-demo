"""Allowlisted diagnostic categories; never echo arguments or exception text."""

from jsonschema import Draft202012Validator

from presentation import BUSINESS_ERRORS

VALIDATORS = frozenset({'required', 'additionalProperties', 'type', 'enum', 'minimum', 'maximum',
                        'minLength', 'maxLength', 'pattern', 'minItems', 'maxItems'})


def error_category(result, arguments, schema=None, cancelled=False):
    if cancelled or result.get('cancelled'):
        return 'CANCELLED'
    if schema is not None:
        try:
            invalid = next(Draft202012Validator(schema).iter_errors(arguments), None)
            if invalid is not None:
                rule = invalid.validator if invalid.validator in VALIDATORS else 'schema'
                return f'INVALID_ARGUMENTS/{rule}'
        except (TypeError, ValueError):
            pass
    data = result.get('structuredContent')
    code = data.get('code') if isinstance(data, dict) else None
    if isinstance(code, str) and code in BUSINESS_ERRORS:
        return code
    # SDK adapters can turn protocol/transport exceptions into text-only results.
    # Recognize known validation wording, but never print the original message.
    content = ' '.join(c.get('text', '') for c in result.get('content', []) if isinstance(c.get('text'), str))
    if 'Input validation error:' in content or 'INVALID_ARGUMENTS' in content:
        return 'INVALID_ARGUMENTS/server'
    return 'TOOL_OR_TRANSPORT_ERROR'
