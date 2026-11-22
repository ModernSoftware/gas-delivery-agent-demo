"""Complete a returned order-history chain using the existing MCP contract."""

import copy
import re
from datetime import timedelta


def ensure_history_start(client, records, budget, cancel):
    """Refresh own history when an active-order question has no first page this turn."""
    if any(r['name'] == 'list_my_orders' and not r['arguments'].get('cursor') for r in records):
        return records
    if cancel.is_set() or budget.calls >= budget.maximum:
        budget.blocked = True
        return records
    budget.calls += 1
    arguments = {'limit': 5}
    try:
        result = client.call_tool_sync(
            f'history-start-{budget.calls}', 'list_my_orders', arguments,
            read_timeout_seconds=timedelta(seconds=30), cancel_signal=cancel
        )
    except Exception:
        result = {'status': 'error', 'content': []}
    budget.observe('list_my_orders', arguments, result, origin='history')
    return records + [{'name': 'list_my_orders', 'arguments': arguments, 'result': result}]


def complete_history(client, records, budget, cancel):
    candidates = [r for r in records if r['name'] == 'list_my_orders']
    successes = [r for r in candidates if r['result'].get('status') == 'success']
    if not successes:
        return records

    first = next((r for r in successes if not r['arguments'].get('cursor')), successes[0])
    record = copy.deepcopy(first)
    cursor = record['arguments'].get('cursor')
    from_cursor = cursor is not None
    visited, identifiers, orders = set(), set(), []
    partial = False
    page = record['result'].get('structuredContent')

    while True:
        try:
            batch = page['orders']
            next_cursor = page['nextCursor']
            valid = (isinstance(batch, list) and len(batch) <= 20 and type(page['count']) is int
                     and page['count'] == len(batch)
                     and all(isinstance(o, dict) and isinstance(o.get('id'), str) for o in batch))
            ids = [o['id'] for o in batch] if valid else []
            valid = (valid and len(set(ids)) == len(ids) and not identifiers.intersection(ids)
                     and (next_cursor is None or (isinstance(next_cursor, str)
                          and re.fullmatch(r'ORD-DEMO-\d{4}', next_cursor)
                          and ids and next_cursor == ids[-1] and next_cursor not in visited)))
            if not valid:
                raise ValueError('Invalid page')
        except (KeyError, TypeError, ValueError):
            partial = True
            break

        orders.extend(batch)
        identifiers.update(ids)
        if next_cursor is None:
            break
        if cancel.is_set():
            partial = True
            break
        visited.add(next_cursor)
        # Reuse a page the agent already fetched in this question, including errors.
        cached = next((r for r in candidates if r['arguments'].get('cursor') == next_cursor), None)
        if cached:
            result = cached['result']
        else:
            if budget.calls >= budget.maximum:
                budget.blocked = True
                partial = True
                break
            budget.calls += 1
            arguments = {'cursor': next_cursor, 'limit': first['arguments'].get('limit', 5)}
            try:
                result = client.call_tool_sync(
                    f'history-page-{budget.calls}', 'list_my_orders', arguments,
                    read_timeout_seconds=timedelta(seconds=30), cancel_signal=cancel
                )
            except Exception:
                result = {'status': 'error', 'content': []}
            budget.observe('list_my_orders', arguments, result, origin='history')
        if cancel.is_set() or result.get('status') != 'success':
            partial = True
            break
        page = result.get('structuredContent')

    record['result']['structuredContent'] = {
        'orders': orders, 'count': len(orders), 'nextCursor': None if not partial else 'incomplete'
    }
    record['history'] = {'partial': partial, 'from_cursor': from_cursor}
    if partial:
        budget.blocked = True
    # Only successful history pages are combined. Business errors remain visible.
    output = []
    inserted = False
    for existing in records:
        if existing['name'] == 'list_my_orders' and existing['result'].get('status') == 'success':
            if not inserted:
                output.append(record)
                inserted = True
        else:
            output.append(existing)
    return output
