"""Run from the repository root: uv run --project agent --frozen python agent/main.py --check."""

import argparse
import logging
import os
import sys

from client import Conversation, DemoError, POLICY_URI, connect, is_timeout, local_url, preflight


def timeout_seconds(value):
    try:
        seconds = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError('Indica un número entero de segundos entre 1 y 1800.') from None

    if not 1 <= seconds <= 1800:
        raise argparse.ArgumentTypeError('El tiempo debe estar entre 1 y 1800 segundos.')

    return seconds


def build_model(provider, model_id, region=None, ollama_url='http://localhost:11434', *, model_timeout=60):
    if not provider or not model_id:
        raise DemoError('Para conversar indica --provider y --model. --check no necesita un modelo.')

    if provider == 'anthropic':
        if not os.environ.get('ANTHROPIC_API_KEY'):
            raise DemoError('Configura ANTHROPIC_API_KEY en el entorno del agente.')

        from strands.models.anthropic import AnthropicModel

        return AnthropicModel(
            model_id=model_id, max_tokens=1024,
            client_args={'max_retries': 0, 'timeout': model_timeout}
        )

    if provider == 'bedrock':
        from botocore.config import Config
        from strands.models.bedrock import BedrockModel

        region = region or os.environ.get('AWS_REGION') or os.environ.get('AWS_DEFAULT_REGION')

        if not region:
            raise DemoError('Indica --region o configura AWS_REGION para Bedrock.')

        return BedrockModel(
            model_id=model_id, max_tokens=1024, region_name=region,
            boto_client_config=Config(
                connect_timeout=10, read_timeout=model_timeout, retries={'total_max_attempts': 1}
            )
        )

    if provider == 'ollama':
        local_url(ollama_url)

        from strands.models.ollama import OllamaModel

        return OllamaModel(
            host=ollama_url, model_id=model_id, max_tokens=1024, keep_alive='15m',
            ollama_client_args={'timeout': model_timeout, 'trust_env': False}
        )

    raise DemoError('Proveedor no admitido.')


def main(argv=None):
    parser = argparse.ArgumentParser(description='Gas a Casa — Demo: agente local de consultas en español.')
    parser.add_argument('--check', action='store_true', help='Comprueba MCP sin crear ni invocar un modelo.')
    parser.add_argument('--mcp-url', default='http://localhost:5173/mcp', help='Endpoint HTTP local de Forge o MCPack.')
    parser.add_argument('--provider', choices=['ollama', 'anthropic', 'bedrock'])
    parser.add_argument('--model', help='Identificador explícito de un modelo que admita herramientas.')
    parser.add_argument('--region', help='Región de Bedrock.')
    parser.add_argument('--ollama-url', default='http://localhost:11434')
    parser.add_argument('--question-timeout', type=timeout_seconds, default=90,
                        help='Segundos antes de solicitar cancelar una pregunta completa (por defecto 90).')
    parser.add_argument('--model-timeout', type=timeout_seconds, default=60,
                        help='Segundos de espera de red del proveedor (por defecto 60; no es el tiempo total de generación).')
    parser.add_argument('--message', help='Una sola pregunta; si se omite, inicia chat interactivo.')
    parser.add_argument('--tracking', action='store_true', help='Incluye seguimiento simulado de pedidos propios.')
    parser.add_argument('--trace', action='store_true', help='Muestra operaciones MCP y tiempos del modelo, sin contenidos.')
    args = parser.parse_args(argv)

    # Provider/transport exceptions may contain raw payloads. Display controlled errors instead.
    logging.disable(logging.CRITICAL)
    stage = 'conexión MCP'

    try:
        if not args.check and (not args.provider or not args.model):
            raise DemoError('Indica --provider y --model, o usa --check sin inferencia.')

        with connect(args.mcp_url, tracking=args.tracking) as client:
            context = preflight(client, tracking=args.tracking)
            customer = context.profile['customer']

            if args.trace:
                print(f'[MCP] resources/read: {POLICY_URI}', file=sys.stderr)

            print(f"Gas a Casa — Demo | {customer['displayName']} | {customer['customerNumber']}")
            print('Datos y entregas ficticios. Solo consultas; identidad configurada en el servidor.')

            if args.check:
                print(f'MCP correcto: {len(context.tools)} herramientas, política JSON, prompt con pregunta y perfil. No se invocó ningún modelo.')
                return 0

            stage = 'configuración del modelo'
            model = build_model(args.provider, args.model, args.region, args.ollama_url,
                                model_timeout=args.model_timeout)
            conversation = Conversation(client, context, model, trace=args.trace, timeout=args.question_timeout)

            if args.trace:
                print(f'[Límites] pregunta: {args.question_timeout} s; espera de red del modelo: {args.model_timeout} s.',
                      file=sys.stderr)

            if args.provider in {'anthropic', 'bedrock'}:
                print('Esta ejecución usa inferencia de pago del proveedor seleccionado.')

            stage = 'consulta al modelo o a sus herramientas'

            if args.message is not None:
                print(conversation.ask(args.message))
                return 0

            print('Escribe tu consulta. /reiniciar borra la conversación; /salir termina.')

            while True:
                question = input('\nTú: ').strip()

                if question == '/salir':
                    return 0
                if question == '/reiniciar':
                    conversation.reset()
                    print('Conversación reiniciada.')
                    continue
                if not question:
                    continue

                try:
                    print('\nAsistente: ' + conversation.ask(question))
                except DemoError as error:
                    print(str(error), file=sys.stderr)

    except (KeyboardInterrupt, EOFError):
        print('\nSesión terminada.')
        return 0
    except DemoError as error:
        print(str(error), file=sys.stderr)
        return 1
    except Exception as error:
        if is_timeout(error):
            print(f'Se agotó la espera durante la {stage}. Revisa el servicio local o la red del proveedor.',
                  file=sys.stderr)
            return 1

        print(
            f'No se pudo completar la {stage}. Revisa Forge, el modelo y las credenciales. '
            'Consulta docs/workshops/05-strands-agent.md; no se muestran datos internos del error.',
            file=sys.stderr
        )
        return 1


if __name__ == '__main__':
    sys.exit(main())
