from django.http import JsonResponse

# Teto do corpo da requisição por rota de envio de arquivo. O Django só confere o tamanho
# depois de receber o upload inteiro (grava num arquivo temporário); sem este corte, alguém
# logado poderia mandar gigabytes e encher o disco antes da validação da foto.
LIMITES_DE_CORPO = {
    "/api/auth/me/foto": 3 * 1024 * 1024,  # a foto vale até 2 MB; sobra o multipart
}


class LimiteDeCorpoMiddleware:
    """Recusa pelo Content-Length, antes de ler o corpo (413). Corpo sem tamanho (chunked)
    também é recusado nessas rotas (411): o gunicorn entrega o tamanho nos envios normais."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        limite = LIMITES_DE_CORPO.get(request.path)
        if limite is not None and request.method in {"POST", "PUT", "PATCH"}:
            tamanho = request.META.get("CONTENT_LENGTH", "")
            if not tamanho.isdigit():
                return JsonResponse({"detail": "Tamanho do envio não informado."}, status=411)
            if int(tamanho) > limite:
                return JsonResponse({"detail": "O envio é grande demais."}, status=413)
        return self.get_response(request)
