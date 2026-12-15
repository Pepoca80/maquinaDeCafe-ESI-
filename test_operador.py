"""Testes da alteração de preço (RN10) e do relatório de vendas (RN12)."""

from datetime import datetime
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

import main
from repositorio import MaquinaRepositorio

client = TestClient(main.app)

DIA_1 = datetime(2026, 3, 10, 12).timestamp()
DIA_2 = datetime(2026, 3, 11, 12).timestamp()


@pytest.fixture(autouse=True)
def banco_isolado(tmp_path):
    db_path = tmp_path / "test_operador.db"
    repo = MaquinaRepositorio(f"sqlite:///{db_path.as_posix()}")
    main.repositorio = repo
    main.maquina = repo.carregar()
    yield db_path
    repo.fechar()


@pytest.fixture(name="auth")
def fixture_auth():
    resp = client.post(
        "/operador/login", json={"usuario": "operador", "senha": "operador123"})
    return {"Authorization": f"Bearer {resp.json()['token']}"}


def mudar_preco(auth, produto_id, preco):
    return client.put(
        f"/operador/produtos/{produto_id}/preco", headers=auth,
        json={"preco": preco})


def comprar(produto_id, instante):
    client.post("/credito", json={"valor": 10.0})
    with patch("time.time", return_value=instante):
        resp = client.post(
            "/pedidos", json={"produtoId": produto_id, "acucar": 0})
    assert resp.status_code == 201
    client.post("/troco")
    # O próximo pedido é feito depois do fim do preparo
    with patch("time.time", return_value=instante + 60):
        client.get("/status")
    return resp.json()["id"]


def test_rotas_novas_sem_token_retornam_401():
    assert client.get("/operador/relatorio").status_code == 401
    assert mudar_preco({}, 1, 5.0).status_code == 401


def test_alterar_preco_atualiza_cardapio_e_cobranca(auth):
    resp = mudar_preco(auth, 1, 3.30)
    assert resp.status_code == 200
    assert resp.json() == {"id": 1, "nome": "Café expresso", "preco": 3.30}
    assert client.get("/produtos").json()[0]["preco"] == 3.30

    client.post("/credito", json={"valor": 10.0})
    pedido = client.post("/pedidos", json={"produtoId": 1, "acucar": 0}).json()
    assert pedido["preco"] == 3.30
    assert pedido["creditoRestante"] == 6.70


@pytest.mark.parametrize("preco", [0, -1.0, 0.001, 4.999])
def test_preco_invalido_retorna_400(auth, preco):
    assert mudar_preco(auth, 1, preco).status_code == 400
    assert client.get("/produtos").json()[0]["preco"] == 4.0


def test_menor_preco_valido_e_aceito(auth):
    assert mudar_preco(auth, 1, 0.01).status_code == 200


def test_alterar_preco_de_bebida_inexistente_retorna_404(auth):
    assert mudar_preco(auth, 99, 5.0).status_code == 404


def test_preco_sobrevive_a_reinicializacao(auth, banco_isolado):
    mudar_preco(auth, 4, 8.0)
    repo = MaquinaRepositorio(f"sqlite:///{banco_isolado.as_posix()}")
    recarregada = repo.carregar()
    repo.fechar()
    assert recarregada.precos["Cappuccino"] == 8.0


def test_relatorio_sem_vendas_retorna_zeros(auth):
    dados = client.get("/operador/relatorio", headers=auth).json()
    assert dados["quantidadeTotal"] == 0
    assert dados["faturamentoTotal"] == 0
    assert len(dados["porBebida"]) == 5


def test_relatorio_soma_por_bebida_com_preco_da_epoca(auth):
    comprar(1, DIA_1)
    mudar_preco(auth, 1, 5.0)
    comprar(1, DIA_1 + 100)
    comprar(4, DIA_1 + 200)

    dados = client.get("/operador/relatorio", headers=auth).json()
    assert dados["quantidadeTotal"] == 3
    assert dados["faturamentoTotal"] == 15.5
    bebidas = {b["produto"]: b for b in dados["porBebida"]}
    assert bebidas["Café expresso"]["quantidade"] == 2
    assert bebidas["Café expresso"]["faturamento"] == 9.0


def test_relatorio_ignora_cancelados(auth):
    client.post("/credito", json={"valor": 10.0})
    with patch("time.time", return_value=DIA_1):
        pedido = client.post(
            "/pedidos", json={"produtoId": 1, "acucar": 0}).json()
        client.post(f"/pedidos/{pedido['id']}/cancelar")
    dados = client.get("/operador/relatorio", headers=auth).json()
    assert dados["quantidadeTotal"] == 0


@pytest.mark.parametrize("filtro, esperado", [
    ("inicio=2026-03-10&fim=2026-03-10", 1),
    ("inicio=2026-03-11", 1),
    ("fim=2026-03-11", 2),
    ("inicio=2026-03-12", 0),
])
def test_relatorio_filtra_por_periodo(auth, filtro, esperado):
    comprar(1, DIA_1)
    comprar(2, DIA_2)
    resp = client.get(f"/operador/relatorio?{filtro}", headers=auth)
    assert resp.json()["quantidadeTotal"] == esperado


def test_relatorio_com_periodo_invertido_retorna_400(auth):
    resp = client.get(
        "/operador/relatorio?inicio=2026-03-11&fim=2026-03-10", headers=auth)
    assert resp.status_code == 400
