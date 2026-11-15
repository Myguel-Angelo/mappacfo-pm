from django.http import HttpRequest


def ip_do_cliente(request: HttpRequest) -> str | None:
    """IP de quem fez a requisição, atrás de um proxy reverso (o Traefik, em produção).

    O REMOTE_ADDR é o IP do proxy, igual para todo mundo. O proxy acrescenta o IP de quem
    se conectou a ele no fim do X-Forwarded-For; o que vem antes foi o cliente que mandou e
    pode ser forjado. Por isso vale só o último item.

    Usado pelo axes (AXES_CLIENT_IP_CALLABLE) só nas settings de produção: sem proxy na
    frente, qualquer um poderia escolher o próprio IP mandando o header.
    """
    encaminhado = request.META.get("HTTP_X_FORWARDED_FOR", "")
    ultimo = encaminhado.rsplit(",", 1)[-1].strip()
    return ultimo or request.META.get("REMOTE_ADDR")
