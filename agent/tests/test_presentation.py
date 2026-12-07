"""Regressions for the real Nova rehearsal and bounded history completion."""

from datetime import datetime, timezone
import io
from pathlib import Path
import sys
import threading
import unittest
from contextlib import redirect_stderr
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from client import ToolBudget
from diagnostics import error_category
from answer_policy import no_evidence_reply, wants_active_orders, wants_quote
from quotes import quote_request_help
from history import complete_history, ensure_history_start
from presentation import amount, history_view, local_time, render_facts, without_thinking


def page(ids, cursor):
    return {'status': 'success', 'structuredContent': {
        'orders': [{'id': identifier} for identifier in ids], 'count': len(ids), 'nextCursor': cursor
    }}


def record(result, arguments=None):
    return {'name': 'list_my_orders', 'arguments': arguments or {}, 'result': result}


class PresentationTests(unittest.TestCase):
    def test_purchase_phrases_select_help_without_turning_confirmation_or_reads_into_quotes(self):
        for question in ['Podria solicitar un Cambio de garrafa de acero de 13 kg?',
                         'Quiero pedir una recarga de garrafa de 13KG a mi direccion con pago en la entrega',
                         'Cotiza 1 unidad de EX-ACERO-13 para address-b', 'Quisiera una cocina portátil']:
            self.assertTrue(wants_quote(question), question)
        for question in ['¿Cómo va mi pedido?', '¿Qué cambios de garrafas ofrecen?',
                         '¿Luis está registrado?', 'Sí, confirma la cotización', 'Descarta la cotización actual']:
            self.assertFalse(wants_quote(question), question)

    def test_quote_help_uses_own_addresses_and_does_not_claim_approval_or_coverage(self):
        profile = {'customer': {'displayName': 'Comercio Demo', 'status': 'approved'},
                   'addresses': [{'id': 'address-b', 'label': 'Comercio ficticio B'}]}
        help_text = quote_request_help(profile)
        self.assertIn('address-b', help_text)
        self.assertNotIn('address-a', help_text)
        self.assertIn('cuántas unidades', help_text)
        self.assertNotIn('tiene cobertura', help_text)
        profile['addresses'].append({'id': 'address-b-2', 'label': 'Sucursal ficticia'})
        self.assertIn('cuál de tus direcciones', quote_request_help(profile))
        self.assertNotIn('Puedes decir «mi dirección»', quote_request_help(profile))
        profile['addresses'] = []
        self.assertIn('No hay una dirección guardada', quote_request_help(profile))
        for state in ['disabled', 'pending_review']:
            profile['customer']['status'] = state
            self.assertIn('no está aprobada', quote_request_help(profile))

    def test_active_statuses_and_absence_require_complete_known_history(self):
        def order(state):
            return {'id': state, 'status': state, 'totalMinor': 100, 'currency': 'UYU',
                    'createdAt': '2026-11-17T10:00:00Z'}
        data = {'orders': [order(s) for s in ['confirmed', 'assigned', 'out_for_delivery', 'delivered', 'cancelled']],
                'nextCursor': None}
        answer = history_view(data, {}, active_only=True)
        self.assertIn('verificados: 3', answer)
        self.assertNotIn('Entregado', answer)
        self.assertNotIn('Cancelado', answer)
        data['orders'] = [order('delivered'), order('cancelled')]
        self.assertIn('No tienes pedidos en curso', history_view(data, {}, active_only=True))
        for history in [{'partial': True}, {'from_cursor': True}]:
            answer = history_view(data, history, active_only=True)
            self.assertNotIn('No tienes pedidos', answer)
            self.assertIn('no se puede confirmar', answer)
        data['orders'] = [order('unknown')]
        self.assertNotIn('No tienes pedidos', history_view(data, {}, active_only=True))

    def test_active_view_selection_never_controls_no_evidence_safety(self):
        for question in ['¿Tengo algún pedido en curso?', 'Mis pedidos activos', '¿Tengo pedidos pendientes?',
                         'Puedes indicarme si tengo algun pedido en progreso?', 'Mis pedidos EN PROGRESO']:
            self.assertTrue(wants_active_orders(question))
        for question in ['Hola', 'Todos mis pedidos', '¿Luis está registrado?', '¿Y lo anterior?']:
            self.assertFalse(wants_active_orders(question))
        # Even a greeting followed by an unsupported question uses the safe fallback.
        self.assertIn('No obtuve datos verificados', no_evidence_reply('Hola, ¿Luis está registrado?'))

    def test_thinking_blocks_multiline_multiple_nested_and_unfinished(self):
        samples = [
            ('<thinking>private\ntext</thinking>Hola.', 'Hola.'),
            ('<THINKING>private</THINKING>Uno.<thinking>private</thinking>Dos.', 'Uno.Dos.'),
            ('<thinking>outer<thinking>inner</thinking>outer</thinking>Fin.', 'Fin.'),
            ('Hola.<thinking>unfinished private', 'Hola.'),
            ('<thinking data-x="1">private</thinking>Fin.', 'Fin.'),
            ('private orphan</thinking>Fin.', 'Fin.'),
            ('<think>private</think>Fin.', 'Fin.'),
            ('Hola.<thinking', 'Hola.'),
            ('<thinking>only private</thinking>', '')
        ]
        for text, expected in samples:
            with self.subTest(text=text):
                self.assertEqual(without_thinking(text), expected)

    def test_money_uses_integer_minor_units_without_rounding_or_locale_dependency(self):
        for value, expected in [(0, 'UYU 0,00'), (1, 'UYU 0,01'), (94000, 'UYU 940,00'),
                                (110000, 'UYU 1.100,00'), (123456789, 'UYU 1.234.567,89')]:
            self.assertEqual(amount(value), expected)
        for invalid in [True, 1.5, -1, '95000']:
            with self.assertRaises(ValueError):
                amount(invalid)

    def test_dates_convert_offset_and_midnight_with_packaged_windows_timezone(self):
        self.assertEqual(local_time('2026-11-17T10:00:00.000Z'), '17/11/2026 07:00 (Montevideo)')
        self.assertEqual(local_time('2026-11-17T01:30:00+00:00'), '16/11/2026 22:30 (Montevideo)')
        self.assertEqual(local_time('2026-11-17T07:00:00-03:00'), '17/11/2026 07:00 (Montevideo)')
        with self.assertRaises(ValueError):
            local_time('2026-11-17T10:00:00')
        # Explicitly read tzdata, independent of the operating system's zone files.
        from importlib.resources import files
        from zoneinfo import ZoneInfo
        with files('tzdata.zoneinfo.America').joinpath('Montevideo').open('rb') as stream:
            zone = ZoneInfo.from_file(stream)
        self.assertEqual(datetime(2026, 11, 17, 10, tzinfo=timezone.utc).astimezone(zone).hour, 7)

    def test_unknown_error_diagnostics_do_not_echo_payload_or_untrusted_codes(self):
        result = {'status': 'error', 'content': [{'text': 'secret-token\nprivate-url'}],
                  'structuredContent': {'code': 'SECRET', 'message': 'private-message'}}
        self.assertEqual(error_category(result, {}), 'TOOL_OR_TRANSPORT_ERROR')
        trace = io.StringIO()
        with redirect_stderr(trace):
            ToolBudget(trace=True).observe('get_order', {'order_id': 'private-id'}, result)
        self.assertNotIn('private', trace.getvalue())
        self.assertNotIn('SECRET', trace.getvalue())
        self.assertNotIn('secret', render_facts([{'name': 'get_order', 'result': result}]))
        for arguments, schema, rule in [
            ({'private-extra': 'secret'}, {'type': 'object', 'additionalProperties': False}, 'additionalProperties'),
            ({}, {'type': 'object', 'required': ['address_id']}, 'required')
        ]:
            self.assertEqual(error_category(result, arguments, schema), f'INVALID_ARGUMENTS/{rule}')

    def test_business_error_cannot_be_converted_to_a_receipt(self):
        result = {'status': 'error', 'structuredContent': {'code': 'ORDER_NOT_FOUND', 'message': 'untrusted'}}
        answer = render_facts([{'name': 'get_order', 'result': result}])
        self.assertIn('No se encontró ese pedido entre tus pedidos.', answer)
        self.assertNotIn('untrusted', answer)

    def test_malformed_success_does_not_fall_back_to_model_facts(self):
        answer = render_facts([{'name': 'get_order', 'result': {'status': 'success', 'structuredContent': {}}}])
        self.assertIn('no se pudieron presentar de forma fiable', answer)


class HistoryTests(unittest.TestCase):
    def test_active_refresh_respects_budget_cancellation_and_redacts_transport_errors(self):
        client = Mock()
        cancel = threading.Event()
        for maximum, cancelled in [(0, False), (8, True)]:
            cancel.set() if cancelled else cancel.clear()
            budget = ToolBudget(maximum)
            self.assertEqual(ensure_history_start(client, [], budget, cancel), [])
            self.assertTrue(budget.blocked)
            client.call_tool_sync.assert_not_called()
        cancel.clear()
        client.call_tool_sync.side_effect = RuntimeError('private-connection-payload')
        budget = ToolBudget()
        records = ensure_history_start(client, [], budget, cancel)
        self.assertEqual(budget.calls, 1)
        self.assertEqual(records[0]['result']['status'], 'error')
        self.assertNotIn('private-', render_facts(records))

    def run_chain(self, pages, maximum=8, cancel=None, arguments=None):
        client = Mock()
        client.call_tool_sync.side_effect = pages[1:]
        budget = ToolBudget(maximum)
        budget.calls = 1
        source = [record(pages[0], arguments)]
        result = complete_history(client, source, budget, cancel or threading.Event())
        return result[0], client, budget

    def test_empty_history_is_complete_without_extra_calls(self):
        result, client, _ = self.run_chain([page([], None)])
        self.assertFalse(result['history']['partial'])
        client.call_tool_sync.assert_not_called()

    def test_repeated_cursor_duplicate_and_malformed_pages_are_partial(self):
        first = page(['ORD-DEMO-0025'], 'ORD-DEMO-0025')
        for bad in [page(['ORD-DEMO-0025'], 'ORD-DEMO-0025'), page(['ORD-DEMO-0025'], None),
                    page([], 'ORD-DEMO-0021'), {'status': 'success', 'structuredContent': {}},
                    {'status': 'error', 'content': [{'text': 'private-error'}]}]:
            with self.subTest(bad=bad):
                result, client, budget = self.run_chain([first, bad])
                self.assertTrue(result['history']['partial'])
                self.assertEqual(result['result']['structuredContent']['count'], 1)
                self.assertEqual(client.call_tool_sync.call_count, 1)
                self.assertTrue(budget.blocked)

    def test_cancel_stops_before_fetching_another_page(self):
        cancel = threading.Event()
        cancel.set()
        result, client, _ = self.run_chain([page(['ORD-DEMO-0025'], 'ORD-DEMO-0025')], cancel=cancel)
        self.assertTrue(result['history']['partial'])
        client.call_tool_sync.assert_not_called()

        # Cancellation wins even when the in-flight page returns successfully.
        cancel.clear()
        client = Mock()
        def finish_late(*args, **kwargs):
            self.assertIs(kwargs['cancel_signal'], cancel)
            cancel.set()
            return page(['ORD-DEMO-0021'], None)
        client.call_tool_sync.side_effect = finish_late
        budget = ToolBudget()
        budget.calls = 1
        output = complete_history(client, [record(page(['ORD-DEMO-0025'], 'ORD-DEMO-0025'))], budget, cancel)
        self.assertTrue(output[0]['history']['partial'])
        self.assertEqual(output[0]['result']['structuredContent']['count'], 1)

    def test_exception_during_continuation_keeps_partial_data(self):
        result, _, _ = self.run_chain([page(['ORD-DEMO-0025'], 'ORD-DEMO-0025'), RuntimeError('private-url')])
        self.assertTrue(result['history']['partial'])
        self.assertEqual(result['result']['structuredContent']['count'], 1)

    def test_explicit_cursor_is_never_claimed_as_entire_account_history(self):
        result, client, _ = self.run_chain([page(['ORD-DEMO-0001'], None)], arguments={'cursor': 'ORD-DEMO-0005'})
        self.assertTrue(result['history']['from_cursor'])
        self.assertFalse(result['history']['partial'])
        client.call_tool_sync.assert_not_called()

        # Presentation must retain cursor scope even if completion was skipped
        # because the model loop reached a limit before the application step.
        answer = render_facts([record(page([], None), {'cursor': 'ORD-DEMO-0001'})])
        self.assertIn('desde la página solicitada', answer)
        self.assertNotIn('Historial completo de tus pedidos', answer)
