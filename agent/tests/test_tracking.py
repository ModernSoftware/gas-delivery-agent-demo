"""Real MCP + Python simulation + independent SQL, only in the disposable harness."""
from concurrent.futures import ThreadPoolExecutor
import json
import logging
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest

from starlette.testclient import TestClient
import uvicorn

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from checkout import Checkout
from client import Conversation, DemoError, READ_TOOLS, connect, preflight
from tracking import Tracking
from test_client import ScriptedModel
import test_checkout_integration as helpers
import web


def simulate(command='step', count=1):
    return subprocess.run([os.environ['CHECKOUT_PYTHON'], 'tests/support/simulate-test.py'],
                          input=json.dumps({'command': command, 'count': count}), text=True,
                          capture_output=True, check=True, timeout=20)


@unittest.skipUnless(os.environ.get('GAS_TRACKING_TEST') == '1', 'Run npm run test:tracking')
class TrackingTests(unittest.TestCase):
    def setUp(self):
        self.url = os.environ['GAS_CHECKOUT_TEST_URL']
        self.client = self.enterContext(connect(self.url, checkout=True, tracking=True))
        self.private = self.enterContext(connect(self.url, application=True, tracking=True))
        self.context = preflight(self.client, checkout=True, tracking=True)
        self.directory = self.enterContext(tempfile.TemporaryDirectory())
        self.checkout = Checkout(self.private, 'customer-a', self.url, os.environ['CHECKOUT_SECRET'],
                                 Path(self.directory) / 'approvals.sqlite3')
        self.tracking = Tracking(self.private, 'customer-a')
        helpers.sql('''DELETE FROM gas_demo.delivery_assignments;
            DELETE FROM gas_demo.order_requests;
            DELETE FROM gas_demo.quotes;
            DELETE FROM gas_demo.inventory_reservations;
            DELETE FROM gas_demo.order_events WHERE order_id > 'ORD-DEMO-0025';
            DELETE FROM gas_demo.order_items WHERE order_id > 'ORD-DEMO-0025';
            DELETE FROM gas_demo.orders WHERE id > 'ORD-DEMO-0025';
            UPDATE gas_demo.inventory SET available=12 WHERE sku='EX-ACERO-13';
            UPDATE gas_demo.simulation_state SET tick=0,paused=true,heartbeat_at=clock_timestamp();
            UPDATE gas_demo.simulation_drivers SET capacity_units=20,busy_until_tick=0;
            UPDATE gas_demo.simulation_drivers SET capacity_units=10,busy_until_tick=2,
              position='{"latitude":-34.904,"longitude":-56.174}' WHERE id='driver-a';
            UPDATE gas_demo.simulation_drivers SET position='{"latitude":-34.908,"longitude":-56.158}' WHERE id='driver-b';
            UPDATE gas_demo.simulation_drivers SET capacity_units=10,
              position='{"latitude":-34.904,"longitude":-56.149}' WHERE id='driver-c';''')

    def order(self, quantity=1):
        args = {'address_id': 'address-a', 'items': [{'sku': 'EX-ACERO-13', 'quantity': quantity}]}
        quote = self.client.call_tool_sync('quote-test', 'quote_order', args)['structuredContent']['quote']
        owner = Checkout.owner('test-' + quote['id'])
        review = self.checkout.offer(owner, quote)
        receipt = self.checkout.confirm(owner, review['reviewId'])
        self.assertEqual(receipt['state'], 'done')
        return receipt['receipt']['id']

    def application(self, model=None, **kwargs):
        return web.create_app(self.client, self.context, lambda: model or ScriptedModel([]),
                              checkout=self.checkout, tracking=self.tracking, **kwargs)

    def browser(self, app):
        browser = self.enterContext(TestClient(app, base_url=helpers.ORIGIN))
        data = browser.get('/api/session').json()
        self.assertTrue(data['trackingEnabled'])
        browser.headers.update({'origin': helpers.ORIGIN, 'x-demo-csrf': data['csrf']})
        return browser

    def test_transactional_lifecycle_uses_reserved_stock_and_preserves_history(self):
        order = self.order()
        initial = self.tracking.read(order)
        self.assertEqual(initial['reason'], 'waiting')
        self.assertIsNone(initial['delivery'])
        simulate()
        assigned = self.tracking.read(order)
        self.assertEqual(assigned['status'], 'assigned')
        # Nearer driver-a is occupied by synthetic background work until tick 2.
        self.assertEqual(assigned['delivery']['driver']['id'], 'driver-b')
        simulate()
        departed = self.tracking.read(order)
        self.assertEqual(departed['status'], 'out_for_delivery')
        simulate(count=3)
        moving = self.tracking.read('SEG' + order[3:])
        self.assertGreater(moving['delivery']['progress'], 0)
        self.assertNotEqual(moving['delivery']['position'], assigned['delivery']['position'])
        # Every invocation is a fresh Python process: progress is durable, not in memory.
        simulate(count=5)
        delivered = self.tracking.read(order)
        self.assertEqual(delivered['status'], 'delivered')
        self.assertEqual(delivered['delivery']['progress'], 1)
        events = helpers.sql('SELECT status FROM gas_demo.order_events WHERE order_id=%s ORDER BY sequence', [order])
        self.assertEqual([e['status'] for e in events], ['confirmed', 'assigned', 'out_for_delivery', 'delivered'])
        self.assertEqual(helpers.sql("SELECT available FROM gas_demo.inventory WHERE sku='EX-ACERO-13'")[0]['available'], 11)
        self.assertEqual(helpers.sql('SELECT payment_status FROM gas_demo.orders WHERE id=%s', [order])[0]['payment_status'], 'due')
        self.assertEqual(self.tracking.read('ORD-DEMO-0025')['reason'], 'historical')
        self.assertEqual(self.tracking.read('ORD-DEMO-0025')['status'], 'out_for_delivery')
        self.order()
        simulate(count=4)
        self.assertEqual(self.tracking.read(order)['delivery']['position'], delivered['delivery']['position'])

    def test_parallel_ticks_do_not_double_assign_and_capacity_zone_reservations_are_required(self):
        first, second, waiting = self.order(), self.order(), self.order()
        with ThreadPoolExecutor(max_workers=2) as executor:
            list(executor.map(lambda _: simulate(), range(2)))
        rows = helpers.sql('SELECT order_id,driver_id FROM gas_demo.delivery_assignments ORDER BY order_id')
        self.assertEqual(len(rows), 2)
        self.assertEqual({r['order_id'] for r in rows}, {first, second})
        self.assertEqual({r['driver_id'] for r in rows}, {'driver-a', 'driver-b'})
        self.assertIsNone(self.tracking.read(waiting)['delivery'])
        simulate(count=10)
        self.assertIsNotNone(self.tracking.read(waiting)['delivery'])
        large = self.order(2)
        helpers.sql('UPDATE gas_demo.simulation_drivers SET capacity_units=1')
        simulate(count=10)
        self.assertIsNone(self.tracking.read(large)['delivery'])
        helpers.sql('UPDATE gas_demo.simulation_drivers SET capacity_units=20')
        helpers.sql('DELETE FROM gas_demo.inventory_reservations WHERE order_id=%s', [large])
        simulate()
        self.assertIsNone(self.tracking.read(large)['delivery'])

    def test_mid_transaction_failure_rolls_back_clock_assignment_and_event(self):
        order = self.order()
        helpers.sql('''CREATE FUNCTION gas_demo.reject_dispatch_event() RETURNS trigger LANGUAGE plpgsql AS $$
          BEGIN IF NEW.status='assigned' THEN RAISE EXCEPTION 'dispatch test failure'; END IF; RETURN NEW; END $$;
          CREATE TRIGGER fail_dispatch BEFORE INSERT ON gas_demo.order_events
          FOR EACH ROW EXECUTE FUNCTION gas_demo.reject_dispatch_event();''')
        try:
            with self.assertRaises(subprocess.CalledProcessError):
                simulate()
            self.assertEqual(helpers.sql('SELECT tick FROM gas_demo.simulation_state')[0]['tick'], 0)
            self.assertEqual(helpers.sql('SELECT count(*) AS n FROM gas_demo.delivery_assignments')[0]['n'], 0)
            self.assertEqual(self.tracking.read(order)['status'], 'confirmed')
        finally:
            helpers.sql('DROP TRIGGER fail_dispatch ON gas_demo.order_events; DROP FUNCTION gas_demo.reject_dispatch_event()')
        simulate()
        self.assertEqual(self.tracking.read(order)['status'], 'assigned')

    def test_lost_confirmation_can_recover_after_dispatch_and_delivery(self):
        quote = self.client.call_tool_sync('quote-test', 'quote_order', helpers.QUOTE_ARGS)['structuredContent']['quote']
        path = Path(self.directory) / 'lost.sqlite3'
        controller = Checkout(helpers.LostResponse(self.private), 'customer-a', self.url, os.environ['CHECKOUT_SECRET'], path)
        owner = Checkout.owner('lost-tracking')
        review = controller.offer(owner, quote)
        self.assertEqual(controller.confirm(owner, review['reviewId'])['state'], 'submitted')
        simulate(count=10)
        restarted = Checkout(self.private, 'customer-a', self.url, os.environ['CHECKOUT_SECRET'], path)
        receipt = restarted.confirm(owner, review['reviewId'])
        self.assertEqual(receipt['state'], 'done')
        self.assertEqual(receipt['receipt']['status'], 'delivered')
        self.assertEqual(helpers.sql('SELECT count(*) AS n FROM gas_demo.order_requests')[0]['n'], 1)
        self.assertEqual(helpers.sql("SELECT available FROM gas_demo.inventory WHERE sku='EX-ACERO-13'")[0]['available'], 11)

    def test_paused_runner_stale_updates_and_read_calls_do_not_advance(self):
        order = self.order()
        simulate('automatic')
        self.assertEqual(self.tracking.read(order)['simulation']['tick'], 0)
        simulate('resume')
        simulate('automatic')
        data = self.tracking.read(order)
        self.assertFalse(data['simulation']['paused'])
        helpers.sql("UPDATE gas_demo.simulation_state SET heartbeat_at=clock_timestamp()-interval '20 seconds'")
        self.assertTrue(self.tracking.read(order)['simulation']['stale'])
        self.assertEqual(self.tracking.read(order)['simulation']['tick'], 1)
        simulate('pause')
        self.assertTrue(self.tracking.read(order)['simulation']['paused'])

    def test_mcp_and_http_reject_foreign_ids_forged_identity_and_actor_change(self):
        for reference in ['ORD-DEMO-0002', 'SEG-DEMO-0002', 'ORD-DEMO-9999']:
            response = self.client.call_tool_sync('foreign-test', 'get_order_tracking', {'reference': reference})
            self.assertEqual(response['status'], 'error')
            self.assertEqual(response['structuredContent']['code'], 'ORDER_NOT_FOUND')
            self.assertNotIn('delivery', response['structuredContent'])
        with self.assertLogs('strands.tools.mcp.mcp_client', level=logging.ERROR):
            invalid = self.client.call_tool_sync('invalid-test', 'get_order_tracking', {'reference': 'ORD-DEMO-0025', 'customer_id': 'customer-b'})
        self.assertEqual(invalid['status'], 'error')
        model = ScriptedModel([])
        browser = self.browser(self.application(model))
        response = browser.post('/api/tracking', json={'reference': 'ORD-DEMO-0002'})
        self.assertEqual(response.status_code, 422)
        self.assertNotIn('delivery', response.json())
        response = browser.post('/api/tracking', json={'reference': 'ORD-DEMO-0025', 'customer_id': 'customer-b'})
        self.assertEqual(response.status_code, 400)
        self.assertEqual(browser.post('/api/tracking', json={'reference': 'ORD-DEMO-0025'}, headers={'x-demo-csrf': 'wrong'}).status_code, 403)
        self.assertEqual(model.requests, [])
        with self.assertRaises(DemoError):
            Tracking(self.private, 'customer-b').read('ORD-DEMO-0025')

    def test_agent_receives_tracking_but_no_operator_tools_and_renders_mcp_facts(self):
        order = self.order()
        simulate(count=4)
        model = ScriptedModel([('get_order_tracking', {'reference': order}), 'Entrega real en dos minutos.'])
        conversation = Conversation(self.client, self.context, model)
        text = conversation.ask(f'¿Dónde está mi pedido {order}?')
        self.assertIn('Seguimiento de ' + order, text)
        self.assertIn('No es una ETA real', text)
        self.assertNotIn('Entrega real en dos minutos', text)
        for request in model.requests:
            self.assertEqual({t['name'] for t in request['tools']}, READ_TOOLS | {'quote_order', 'get_order_tracking'})

    @unittest.skipUnless(os.environ.get('GAS_CHECKOUT_BROWSER_TEST') == '1', 'Run npm run test:tracking:browser')
    def test_browser_tracking(self):
        order = self.order()
        simulate(count=4)
        model = ScriptedModel([])
        with socket.socket() as sock:
            sock.bind(('127.0.0.1', 0))
            port = sock.getsockname()[1]
            app = self.application(model, port=port)
            server = uvicorn.Server(uvicorn.Config(app, log_level='critical', access_log=False))
            thread = threading.Thread(target=lambda: server.run(sockets=[sock]), daemon=True)
            thread.start()
            try:
                for _ in range(100):
                    if server.started:
                        break
                    time.sleep(.05)
                self.assertTrue(server.started)
                subprocess.run([shutil.which('node'), 'tests/web.tracking.browser.mjs'], check=True, timeout=100,
                               env={**os.environ, 'GAS_WEB_TEST_URL': f'http://127.0.0.1:{port}', 'GAS_TRACKING_ORDER': order})
                self.assertEqual(model.requests, [])
            finally:
                server.should_exit = True
                thread.join(10)
                self.assertFalse(thread.is_alive())
