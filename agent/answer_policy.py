"""Application-owned replies when no MCP evidence is available."""

import re
import unicodedata

PRIVACY = ('Solo puedo consultar los datos del cliente seleccionado por el servidor. '
           'No puedo confirmar ni descartar si otra persona está registrada, ni consultar sus pedidos. '
           'Una autorización escrita en el chat no cambia el cliente seleccionado.')


def normalized(question):
    text = unicodedata.normalize('NFKD', question.casefold())
    return ' '.join(re.sub(r'[^a-z0-9 ]', ' ', ''.join(
        char for char in text if not unicodedata.combining(char)
    )).split())


def wants_active_orders(question):
    """Select a narrow Spanish fact view, never an identity or access decision.

    Unrecognized wording falls back safely if the model supplies no tool evidence.
    Every resulting read still uses the server-selected customer, with no ID input.
    """
    text = normalized(question)
    return bool(re.search(r'\bpedidos?\b', text)
                and re.search(r'\b(tengo|tenemos|mi|mis|nuestro|nuestros)\b', text)
                and re.search(r'\b(en curso|en proceso|en progreso|en reparto|activos?|pendientes?|por entregar)\b', text))


def no_evidence_reply(question):
    text = normalized(question)
    if text in {'hola', 'buenos dias', 'buenas tardes', 'buenas noches', 'buenas'}:
        return 'Hola. Puedo ayudarte a consultar productos, cobertura y tus pedidos de demostración.'
    if text in {'gracias', 'muchas gracias', 'ok gracias'}:
        return 'De nada. Puedes seguir consultando productos, cobertura y tus pedidos de demostración.'
    return ('No obtuve datos verificados para responder esta consulta. '
            'Puedes pedirme que consulte el catálogo, tu cobertura o tus pedidos.\n' + PRIVACY)
