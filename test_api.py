from unittest.mock import patch
import pytest
from fastapi.testclient import TestClient
import main
from repositorio import MaquinaRepositorio

client = TestClient(main.app)


@pytest.fixture(autouse=True)
def banco_isolado(tmp_path):
    db_path = tmp_path / "test_maquina.db"
    repo = MaquinaRepositorio(f"sqlite:///{db_path.as_posix()}")
    main.repositorio = repo
    main.maquina = repo.carregar()
    yield db_path
    repo.fechar()


def test_fluxo_completo_cliente():
    resp_produtos = client.get("/produtos")
    assert resp_produtos.status_code == 200
    assert len(resp_produtos.json()) == 5
    assert resp_produtos.json()[0]["disponivel"] is True

    resp_credito = client.post("/credito", json={"valor": 10.0})
    assert resp_credito.status_code == 200
    assert resp_credito.json()["credito"] == 10.0

    with patch("time.time") as mock_time:
        mock_time.return_value = 1000.0
        resp_pedido = client.post(
            "/pedidos", json={"produtoId": 4, "acucar": 2})
        assert resp_pedido.status_code == 201
        dados = resp_pedido.json()
        assert dados["id"] == 1
        assert dados["status"] == "EM_PREPARO"
        assert dados["creditoRestante"] == 3.50

        # Novo pedido durante preparo retorna 409
        resp_ocupada = client.post(
            "/pedidos", json={"produtoId": 1, "acucar": 0})
        assert resp_ocupada.status_code == 409

        # Após 12 segundos, consulta marca o pedido como CONCLUIDO
        mock_time.return_value = 1015.0
        resp_consulta = client.get("/pedidos/1")
        assert resp_consulta.status_code == 200
        assert resp_consulta.json()["status"] == "CONCLUIDO"

    # Pedido sem saldo suficiente retorna 402
    resp_sem_saldo = client.post(
        "/pedidos", json={"produtoId": 5, "acucar": 0})
    assert resp_sem_saldo.status_code == 402

    # Troco devolve R$ 3,50 e zera saldo
    resp_troco = client.post("/troco")
    assert resp_troco.status_code == 200
    assert resp_troco.json() == {"valorDevolvido": 3.50, "credito": 0.0}


def test_cancelamento_via_api():
    client.post("/credito", json={"valor": 10.0})
    with patch("time.time", return_value=2000.0):
        resp_pedido = client.post(
            "/pedidos", json={"produtoId": 1, "acucar": 1})
        pedido_id = resp_pedido.json()["id"]

        resp_cancel = client.post(f"/pedidos/{pedido_id}/cancelar")
        assert resp_cancel.status_code == 200
        assert resp_cancel.json()["status"] == "CANCELADO"
        assert resp_cancel.json()["creditoRestante"] == 10.0


def test_codigos_de_erro_api():
    # Bebida inexistente (404)
    assert client.post(
        "/pedidos", json={"produtoId": 99, "acucar": 0}).status_code == 404
    # Pedido inexistente (404)
    assert client.get("/pedidos/999").status_code == 404
    # Crédito inválido (400)
    assert client.post("/credito", json={"valor": 3.0}).status_code == 400
    # Açúcar inválido (400)
    client.post("/credito", json={"valor": 10.0})
    assert client.post(
        "/pedidos", json={"produtoId": 1, "acucar": 5}).status_code == 400


def test_persistencia_apos_reinicializacao(banco_isolado):
    client.post("/credito", json={"valor": 10.0})
    client.post("/pedidos", json={"produtoId": 1, "acucar": 2})

    # Simula reinicialização abrindo nova conexão no mesmo banco SQLite
    novo_repo = MaquinaRepositorio(f"sqlite:///{banco_isolado.as_posix()}")
    maquina_recarregada = novo_repo.carregar()
    novo_repo.fechar()

    assert maquina_recarregada.credito == 6.0
    assert maquina_recarregada.estoque["agua"] == 1960
    assert maquina_recarregada.estoque["acucar"] == 290
    assert 1 in maquina_recarregada.pedidos
    assert maquina_recarregada.pedidos[1]["produto"] == "Café expresso"


def test_consulta_status_e_erro_estoque_insuficiente():
    resp_status = client.get("/status")
    assert resp_status.status_code == 200
    assert resp_status.json() == {"estado": "PRONTA", "credito": 0.0}

    client.post("/credito", json={"valor": 10.0})
    main.maquina.estoque["agua"] = 10
    resp_falta = client.post("/pedidos", json={"produtoId": 1, "acucar": 0})
    assert resp_falta.status_code == 409


def test_cancelamento_pedido_ja_concluido_retorna_409():
    client.post("/credito", json={"valor": 10.0})
    with patch("time.time") as mock_time:
        mock_time.return_value = 3000.0
        resp_pedido = client.post(
            "/pedidos", json={"produtoId": 1, "acucar": 0})
        pedido_id = resp_pedido.json()["id"]

        # Avança além dos 5s do expresso e tenta cancelar
        mock_time.return_value = 3010.0
        resp_cancel = client.post(f"/pedidos/{pedido_id}/cancelar")
        assert resp_cancel.status_code == 409


def test_pedido_em_manutencao_e_limpeza_retorna_503():
    client.post("/credito", json={"valor": 10.0})
    main.maquina.estado.entrar_manutencao()

    resp_manut = client.post("/pedidos", json={"produtoId": 1, "acucar": 0})
    assert resp_manut.status_code == 503

    main.maquina.contador_preparos = 30
    main.maquina.estado.sair_manutencao()
    resp_limpeza = client.post("/pedidos", json={"produtoId": 1, "acucar": 0})
    assert resp_limpeza.status_code == 503

def _token_operador():
    resp = client.post(
        "/operador/login", json={"usuario": "operador", "senha": "operador123"})
    assert resp.status_code == 200
    return resp.json()["token"]


def test_login_operador_credenciais_invalidas_retorna_401():
    resp = client.post(
        "/operador/login", json={"usuario": "operador", "senha": "errada"})
    assert resp.status_code == 401
    assert resp.json()["erro"] == "NAO_AUTORIZADO"


def test_estoque_sem_token_ou_token_falso_retorna_401():
    assert client.get("/operador/estoque").status_code == 401
    resp = client.get(
        "/operador/estoque", headers={"Authorization": "Bearer falso"})
    assert resp.status_code == 401


def test_estoque_com_token_retorna_reservatorios_cheios():
    token = _token_operador()
    resp = client.get(
        "/operador/estoque", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 200
    itens = {r["item"]: r for r in resp.json()["reservatorios"]}
    assert len(itens) == 6
    assert itens["agua"]["atual"] == 2000
    assert itens["agua"]["capacidade"] == 2000
    assert all(r["nivelBaixo"] is False for r in itens.values())


def test_estoque_sinaliza_nivel_baixo():
    token = _token_operador()
    main.maquina.estoque["copos"] = 9
    resp = client.get(
        "/operador/estoque", headers={"Authorization": f"Bearer {token}"})
    itens = {r["item"]: r for r in resp.json()["reservatorios"]}
    assert itens["copos"]["nivelBaixo"] is True
    assert itens["leite"]["nivelBaixo"] is False


def _auth():
    return {"Authorization": f"Bearer {_token_operador()}"}


def test_rotas_de_manutencao_sem_token_retornam_401():
    for rota in ("/operador/manutencao/entrar", "/operador/manutencao/sair",
                 "/operador/limpeza"):
        assert client.post(rota).status_code == 401
    resp = client.post(
        "/operador/reabastecer", json={"item": "agua", "quantidade": 10})
    assert resp.status_code == 401


def test_ciclo_completo_manutencao_limpeza_e_reabastecimento():
    auth = _auth()
    main.maquina.contador_preparos = 30
    main.maquina.estoque["agua"] = 1500

    resp = client.post("/operador/manutencao/entrar", headers=auth)
    assert resp.status_code == 200
    assert resp.json() == {"estado": "MANUTENCAO"}

    resp = client.post(
        "/operador/reabastecer", headers=auth,
        json={"item": "agua", "quantidade": 500})
    assert resp.status_code == 200
    assert resp.json() == {"item": "agua", "atual": 2000, "capacidade": 2000}

    resp = client.post("/operador/limpeza", headers=auth)
    assert resp.status_code == 200
    assert resp.json()["contadorPreparos"] == 0

    resp = client.post("/operador/manutencao/sair", headers=auth)
    assert resp.status_code == 200
    assert resp.json()["estado"] == "PRONTA"
    assert client.get("/status").json()["estado"] == "PRONTA"


def test_sair_sem_limpeza_apos_30_preparos_mantem_bloqueio():
    auth = _auth()
    main.maquina.contador_preparos = 30
    client.post("/operador/manutencao/entrar", headers=auth)
    resp = client.post("/operador/manutencao/sair", headers=auth)
    assert resp.status_code == 200
    assert resp.json()["estado"] == "AGUARDANDOLIMPEZA"


def test_entrar_manutencao_durante_preparo_retorna_409():
    auth = _auth()
    client.post("/credito", json={"valor": 10.0})
    with patch("time.time") as mock_time:
        mock_time.return_value = 5000.0
        client.post("/pedidos", json={"produtoId": 1, "acucar": 0})

        resp = client.post("/operador/manutencao/entrar", headers=auth)
        assert resp.status_code == 409
        assert resp.json()["erro"] == "ESTADO_INVALIDO"

        # Depois dos 5 s do expresso, o preparo termina e a entrada é aceita
        mock_time.return_value = 5010.0
        resp = client.post("/operador/manutencao/entrar", headers=auth)
        assert resp.status_code == 200


def test_operacoes_de_operador_fora_da_manutencao_retornam_409():
    auth = _auth()
    resp = client.post(
        "/operador/reabastecer", headers=auth,
        json={"item": "agua", "quantidade": 10})
    assert resp.status_code == 409
    assert client.post("/operador/limpeza", headers=auth).status_code == 409
    assert client.post(
        "/operador/manutencao/sair", headers=auth).status_code == 409

    client.post("/operador/manutencao/entrar", headers=auth)
    assert client.post(
        "/operador/manutencao/entrar", headers=auth).status_code == 409


def test_reabastecer_valida_item_quantidade_e_capacidade():
    auth = _auth()
    client.post("/operador/manutencao/entrar", headers=auth)

    def repor(item, quantidade):
        return client.post(
            "/operador/reabastecer", headers=auth,
            json={"item": item, "quantidade": quantidade}).status_code

    assert repor("vodka", 10) == 404
    assert repor("agua", 0) == 400
    assert repor("agua", 1) == 400   # já está cheio (2000/2000)
    assert main.maquina.estoque["agua"] == 2000


def test_estado_de_manutencao_sobrevive_a_reinicializacao(banco_isolado):
    client.post("/operador/manutencao/entrar", headers=_auth())
    novo_repo = MaquinaRepositorio(f"sqlite:///{banco_isolado.as_posix()}")
    recarregada = novo_repo.carregar()
    novo_repo.fechar()
    assert type(recarregada.estado).__name__ == "EstadoManutencao"