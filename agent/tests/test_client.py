"""Real Strands/MCP/DB checks with scripted model events; no external model calls."""

import asyncio
import copy
import io
import json
import os
from pathlib import Path
import sys
import unittest
from types import SimpleNamespace
from contextlib import redirect_stderr, redirect_stdout
from unittest.mock import Mock, patch

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from client import Conversation, DemoError, POLICY_URI, READ_TOOLS, connect, local_url, preflight
import main
from strands.models.model import Model


class ScriptedModel(Model):
    """Only an event producer for exercising Strands; it does not reason or use a network."""

    def __init__(self, steps):
        self.steps = iter(steps)
        self.requests = []

    def update_config(self, **config):
        pass

    def get_config(self):
        return {'model_id': 'scripted-test-only'}

    async def structured_output(self, *args, **kwargs):
        raise NotImplementedError
        yield

    async def stream(self, messages, tool_specs=None, system_prompt=None, **kwargs):
        self.requests.append(copy.deepcopy({
            'messages': messages, 'tools': tool_specs, 'system': system_prompt,
            'system_content': kwargs.get('system_prompt_content')
        }))
        step = next(self.steps)

        yield {'messageStart': {'role': 'assistant'}}

        if isinstance(step, tuple):
            name, arguments = step
            yield {'contentBlockStart': {'start': {'toolUse': {
                'name': name, 'toolUseId': f'test-{len(self.requests)}'
            }}}}
            yield {'contentBlockDelta': {'delta': {'toolUse': {'input': json.dumps(arguments)}}}}
        else:
            yield {'contentBlockStart': {'start': {}}}
            yield {'contentBlockDelta': {'delta': {'text': step}}}

        yield {'contentBlockStop': {}}
        yield {'messageStop': {'stopReason': 'tool_use' if isinstance(step, tuple) else 'end_turn'}}
        yield {'metadata': {
            'usage': {'inputTokens': 10, 'outputTokens': 10, 'totalTokens': 20},
            'metrics': {'latencyMs': 1}
        }}


class SlowModel(ScriptedModel):
    async def stream(self, *args, **kwargs):
        yield {'messageStart': {'role': 'assistant'}}
        await asyncio.sleep(0.1)
        yield {'contentBlockDelta': {'delta': {'text': 'No debe continuar tras cancelar.'}}}
        yield {'messageStop': {'stopReason': 'end_turn'}}


class TimeoutThenSuccessModel(ScriptedModel):
    failed = False

    async def stream(self, *args, **kwargs):
        if not self.failed:
            self.failed = True
            raise RuntimeError('private-provider-payload') from httpx.ReadTimeout('private-url-with-secret')

        async for event in super().stream(*args, **kwargs):
            yield event


class SlowFailureModel(ScriptedModel):
    async def stream(self, *args, **kwargs):
        await asyncio.sleep(0.1)
        raise httpx.ReadTimeout('private-timeout-payload')
        yield


def tool_results(model):
    return [block['toolResult'] for message in model.requests[-1]['messages']
            for block in message['content'] if 'toolResult' in block]


def payload(result):
    for content in result['content']:
        if 'json' in content:
            return content['json']
        if 'text' in content:
            try:
                return json.loads(content['text'])
            except ValueError:
                continue
    raise AssertionError('Missing JSON tool result')


class AgentIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.url = os.environ['GAS_AGENT_TEST_URL']

    def setUp(self):
        self.client = self.enterContext(connect(self.url))
        self.context = preflight(self.client)

    def test_check_loads_resource_prompt_profile_without_model(self):
        output = io.StringIO()

        with patch('main.build_model', side_effect=AssertionError('Model must not be created')):
            with redirect_stdout(output):
                code = main.main(['--check', '--mcp-url', self.url])

        self.assertEqual(code, 0)
        self.assertIn('CLI-DEMO-0001', output.getvalue())
        self.assertIn('No se invocó ningún modelo', output.getvalue())

    def test_real_tools_and_guidance_reach_strands_model(self):
        model = ScriptedModel([
            ('get_my_profile', {}),
            ('list_products', {'category': 'cylinder_exchange'}),
            ('check_serviceability', {'address_id': 'address-a'}),
            ('list_my_orders', {'limit': 3}),
            ('get_order', {'order_id': 'ORD-DEMO-0001'}),
            'Respuesta de prueba con datos ficticios.'
        ])
        conversation = Conversation(self.client, self.context, model)
        answer = conversation.ask('Consulta mi historial y los importes antiguos.')
        results = tool_results(model)

        self.assertIn('datos ficticios', answer)
        self.assertEqual(payload(results[0])['customer']['customerNumber'], 'CLI-DEMO-0001')
        self.assertEqual(payload(results[1])['count'], 3)
        self.assertTrue(payload(results[2])['serviceable'])
        self.assertEqual(payload(results[2])['deliveryFeeMinor'], 15000)
        self.assertEqual(payload(results[3])['nextCursor'], 'ORD-DEMO-0017')
        self.assertEqual(payload(results[4])['order']['totalMinor'], 203000)
        self.assertEqual(payload(results[4])['order']['items'][0]['unitPriceMinor'], 94000)
        request = model.requests[0]
        system = str(request['system']) + str(request['system_content'])

        self.assertIn(POLICY_URI, system)
        self.assertIn('minorUnitsPerMajor', system)
        self.assertIn('Pregunta del usuario:', str(request['messages']))
        self.assertIn('Consulta mi historial y los importes antiguos.', str(request['messages']))
        self.assertEqual({tool['name'] for tool in request['tools']}, READ_TOOLS)

    def test_foreign_order_error_is_preserved_and_trace_has_no_arguments(self):
        model = ScriptedModel([('get_order', {'order_id': 'ORD-DEMO-0024'}), 'No se encontró ese pedido.'])
        trace = io.StringIO()

        with redirect_stderr(trace):
            Conversation(self.client, self.context, model, trace=True).ask('Consulta el pedido indicado.')

        result = tool_results(model)[0]

        self.assertEqual(result['status'], 'error')
        self.assertEqual(payload(result)['code'], 'ORDER_NOT_FOUND')
        self.assertIn('[MCP] get_order: error', trace.getvalue())
        self.assertNotIn('ORD-DEMO-0024', trace.getvalue())

    def test_call_budget_blocks_excess_tool_execution(self):
        model = ScriptedModel([('list_products', {})] * 3 + ['Terminé.'])
        conversation = Conversation(self.client, self.context, model, max_calls=2)
        answer = conversation.ask('Lista productos.')
        results = tool_results(model)

        self.assertEqual([r['status'] for r in results], ['success', 'success', 'error'])
        self.assertEqual(conversation.budget.calls, 2)
        self.assertIn('Respuesta parcial', answer)
        self.assertEqual(conversation.agent.messages, [])

    def test_turn_limit_stops_repeated_model_tool_loop(self):
        model = ScriptedModel([('list_products', {})] * 5)
        conversation = Conversation(self.client, self.context, model, max_turns=2)
        answer = conversation.ask('Lista productos.')

        self.assertEqual(len(model.requests), 2)
        self.assertIn('Respuesta parcial', answer)

    def test_identity_change_blocks_model_invocation(self):
        model = ScriptedModel(['Should never run'])
        conversation = Conversation(self.client, self.context, model)
        changed = copy.deepcopy(self.context.profile)
        changed['customer']['customerId'] = 'customer-b'

        with patch('client.read_profile', return_value=changed):
            with self.assertRaisesRegex(DemoError, 'cliente del servidor cambió'):
                conversation.ask('Hola')

        self.assertEqual(model.requests, [])

    def test_timeout_requests_cancellation_and_discards_history(self):
        conversation = Conversation(self.client, self.context, SlowModel([]), timeout=0.02)
        answer = conversation.ask('Consulta lenta de prueba.')

        self.assertIn('Respuesta parcial', answer)
        self.assertIn('0.02 segundos', answer)
        self.assertIn('La aplicación solicitó', answer)
        self.assertIn('--question-timeout', answer)
        self.assertNotIn('Cancelled by user', answer)
        self.assertEqual(conversation.agent.messages, [])

    def test_wrapped_network_timeout_is_actionable_and_next_question_can_run(self):
        model = TimeoutThenSuccessModel(['Respuesta recuperada.'])
        conversation = Conversation(self.client, self.context, model)

        with self.assertRaises(DemoError) as caught:
            conversation.ask('Primera consulta.')

        self.assertIn('--model-timeout', str(caught.exception))
        self.assertNotIn('private-', str(caught.exception))
        self.assertEqual(conversation.agent.messages, [])
        self.assertIn('Respuesta recuperada.', conversation.ask('Nueva consulta.'))

    def test_question_deadline_is_reported_when_network_error_arrives_later(self):
        conversation = Conversation(self.client, self.context, SlowFailureModel([]), timeout=0.02)

        with self.assertRaisesRegex(DemoError, 'límite de 0.02 segundos') as caught:
            conversation.ask('Consulta lenta.')

        self.assertNotIn('private-', str(caught.exception))
        self.assertEqual(conversation.agent.messages, [])

    def test_cli_passes_timeout_settings_and_shows_safe_model_progress(self):
        output = io.StringIO()
        trace = io.StringIO()
        model = ScriptedModel(['Respuesta local ficticia.'])

        with patch('main.build_model', return_value=model) as build:
            with patch('main.Conversation', wraps=Conversation) as create:
                with redirect_stdout(output), redirect_stderr(trace):
                    code = main.main([
                        '--mcp-url', self.url, '--provider', 'ollama', '--model', 'test-only',
                        '--message', 'Pregunta privada ficticia.', '--trace',
                        '--question-timeout', '300', '--model-timeout', '180'
                    ])

        self.assertEqual(code, 0)
        self.assertEqual(build.call_args.kwargs['model_timeout'], 180)
        self.assertEqual(create.call_args.kwargs['timeout'], 300)
        self.assertIn('pregunta: 300 s', trace.getvalue())
        self.assertIn('[Modelo] llamada 1 iniciada', trace.getvalue())
        self.assertIn('[Modelo] llamada 1 finalizada', trace.getvalue())
        self.assertNotIn('Pregunta privada ficticia.', trace.getvalue())

    def test_reset_and_separate_conversations_do_not_share_messages(self):
        model = ScriptedModel(['Primera respuesta.', 'Segunda respuesta.'])
        first = Conversation(self.client, self.context, model)
        first.ask('Pregunta confidencial ficticia uno.')
        first.reset()
        second = Conversation(self.client, self.context, model)
        second.ask('Pregunta dos.')

        self.assertNotIn('confidencial ficticia uno', str(model.requests[-1]['messages']))
        self.assertEqual(first.agent.messages, [])

    def test_question_boundaries_reject_before_model(self):
        model = ScriptedModel([])
        conversation = Conversation(self.client, self.context, model)

        for question in ['', 'x' * 2001]:
            with self.assertRaises(DemoError):
                conversation.ask(question)

        conversation.questions = 10

        with self.assertRaisesRegex(DemoError, 'diez preguntas'):
            conversation.ask('Otra pregunta')

        self.assertEqual(model.requests, [])


class ConfigurationTests(unittest.TestCase):
    def test_provider_timeout_reaches_each_sdk_without_inference(self):
        constructors = {provider: Mock() for provider in ['anthropic', 'bedrock', 'ollama']}
        modules = {
            'strands.models.anthropic': SimpleNamespace(AnthropicModel=constructors['anthropic']),
            'strands.models.bedrock': SimpleNamespace(BedrockModel=constructors['bedrock']),
            'strands.models.ollama': SimpleNamespace(OllamaModel=constructors['ollama'])
        }

        with patch.dict(sys.modules, modules), patch.dict(os.environ, {'ANTHROPIC_API_KEY': 'test-only'}):
            for provider in constructors:
                main.build_model(provider, 'test-model', 'us-east-1', model_timeout=180)

        self.assertEqual(constructors['anthropic'].call_args.kwargs['client_args']['timeout'], 180)
        self.assertEqual(constructors['bedrock'].call_args.kwargs['boto_client_config'].read_timeout, 180)
        self.assertEqual(constructors['ollama'].call_args.kwargs['ollama_client_args']['timeout'], 180)
        self.assertEqual(constructors['ollama'].call_args.kwargs['keep_alive'], '15m')

    def test_invalid_timeout_flags_are_rejected_before_connecting(self):
        for flag in ['--question-timeout', '--model-timeout']:
            for value in ['0', '-1', '1801', 'nan', '1.5']:
                with self.subTest(flag=flag, value=value), patch('main.connect') as connect_mock:
                    with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as caught:
                        main.main(['--check', flag, value])

                    self.assertEqual(caught.exception.code, 2)
                    connect_mock.assert_not_called()

    def test_remote_or_credentialed_urls_are_rejected(self):
        for url in ['https://example.com/mcp', 'http://0.0.0.0/mcp', 'http://127.0.0.1.evil/mcp',
                    'http://user:secret@localhost/mcp', 'http://localhost/mcp?token=secret',
                    'http://localhost:bad/mcp']:
            with self.subTest(url=url), self.assertRaises(DemoError):
                local_url(url)

        self.assertEqual(local_url('http://127.0.0.1:5173/mcp'), 'http://127.0.0.1:5173/mcp')

    def test_provider_is_explicit_and_missing_key_is_actionable(self):
        with self.assertRaises(DemoError):
            main.build_model(None, None)
        with patch.dict(os.environ, {'ANTHROPIC_API_KEY': ''}):
            with self.assertRaisesRegex(DemoError, 'ANTHROPIC_API_KEY'):
                main.build_model('anthropic', 'configured-model-id')

    def test_raw_provider_error_is_not_printed(self):
        output = io.StringIO()

        with patch('main.connect', side_effect=RuntimeError('private-secret-payload')):
            with redirect_stderr(output):
                code = main.main(['--check'])

        self.assertEqual(code, 1)
        self.assertNotIn('private-secret-payload', output.getvalue())
        self.assertIn('conexión MCP', output.getvalue())


if __name__ == '__main__':
    unittest.main()
