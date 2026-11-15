import pytest
from django.test import RequestFactory

from core.ip import ip_do_cliente


@pytest.mark.parametrize(
    ("encaminhado", "esperado"),
    [
        ("203.0.113.7", "203.0.113.7"),
        # O cliente mandou um X-Forwarded-For forjado; o proxy acrescentou o IP real no fim.
        ("1.2.3.4, 203.0.113.7", "203.0.113.7"),
        ("1.2.3.4,203.0.113.7 ", "203.0.113.7"),
    ],
)
def test_usa_o_ultimo_ip_do_x_forwarded_for(encaminhado, esperado):
    request = RequestFactory().get("/", HTTP_X_FORWARDED_FOR=encaminhado, REMOTE_ADDR="172.18.0.2")

    assert ip_do_cliente(request) == esperado


@pytest.mark.parametrize("encaminhado", [None, "", " "])
def test_sem_x_forwarded_for_usa_o_remote_addr(encaminhado):
    extra = {} if encaminhado is None else {"HTTP_X_FORWARDED_FOR": encaminhado}
    request = RequestFactory().get("/", REMOTE_ADDR="172.18.0.2", **extra)

    assert ip_do_cliente(request) == "172.18.0.2"
