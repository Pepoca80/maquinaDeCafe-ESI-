"""Camada de API REST (FastAPI) para controle da máquina de café."""

from datetime import datetime
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from maquina import CARDAPIO, ErroMaquina
from repositorio import MaquinaRepositorio

app = FastAPI(title="API Máquina de Café", version="1.0.0")

repositorio = MaquinaRepositorio()
maquina = repositorio.carregar()


class CreditoRequest(BaseModel):
    """Payload de entrada para inserção de crédito."""

    valor: float


class PedidoRequest(BaseModel):
    """Payload de entrada para criação de pedido."""

    produtoId: int
    acucar: int


MAPA_PRODUTOS = {
    1: "Café expresso",
    2: "Café longo",
    3: "Café com leite",
    4: "Cappuccino",
    5: "Chocolate quente",
}


@app.exception_handler(ValueError)
async def value_error_handler(_request: Request, exc: ValueError):
    """Converte erros de validação de domínio nos códigos HTTP adequados."""
    msg = str(exc)
    if "inexistente" in msg:
        status = 404
    elif "Crédito insuficiente" in msg:
        status = 402
    elif "Estoque insuficiente" in msg:
        status = 409
    else:
        status = 400
    return JSONResponse(status_code=status, content={"erro": "REGRA_NEGOCIO", "mensagem": msg})


@app.exception_handler(ErroMaquina)
async def erro_maquina_handler(_request: Request, exc: ErroMaquina):
    """Converte conflitos e indisponibilidades de estado da máquina em HTTP."""
    msg = str(exc)
    if "preparando outra bebida" in msg or "não está em preparo" in msg:
        return JSONResponse(
            status_code=409, content={"erro": "MAQUINA_OCUPADA", "mensagem": msg}
        )
    if "manutenção" in msg or "aguardando limpeza" in msg:
        return JSONResponse(
            status_code=503, content={"erro": "MAQUINA_INDISPONIVEL", "mensagem": msg}
        )
    return JSONResponse(status_code=400, content={"erro": "ERRO_REQUISICAO", "mensagem": msg})


@app.get("/produtos")
def listar_produtos():
    """Lista o cardápio com preço, tempo de preparo e disponibilidade."""
    produtos = []
    for prod_id, nome in MAPA_PRODUTOS.items():
        if nome in CARDAPIO:
            produtos.append({
                "id": prod_id,
                "nome": nome,
                "preco": CARDAPIO[nome]["preco"],
                "tempo_preparo": CARDAPIO[nome]["tempo"],
                "disponivel": maquina.produto_disponivel(nome),
            })
    return produtos


@app.get("/status")
def consultar_status():
    """Retorna o estado operacional atual e o saldo disponível."""
    maquina.estado.atualizar_status()
    repositorio.salvar(maquina)
    return {
        "estado": type(maquina.estado).__name__.replace("Estado", "").upper(),
        "credito": maquina.credito,
    }


@app.post("/credito")
def inserir_credito(req: CreditoRequest):
    """Adiciona crédito ao saldo do cliente."""
    maquina.inserir_credito(req.valor)
    repositorio.salvar(maquina)
    return {"credito": maquina.credito}


@app.post("/pedidos", status_code=201)
def criar_pedido(req: PedidoRequest):
    """Cria um novo pedido, debita estoque/saldo e inicia o preparo."""
    bebida = MAPA_PRODUTOS.get(req.produtoId)
    if not bebida:
        raise ValueError("Bebida inexistente.")

    maquina.estado.fazer_pedido(bebida, req.acucar)
    pedido = maquina.pedidos[maquina.pedido_atual_id]
    repositorio.salvar(maquina)

    previsao_iso = datetime.fromtimestamp(
        pedido["previsao_termino"]
    ).isoformat(timespec="seconds")

    return {
        "id": pedido["id"],
        "produto": pedido["produto"],
        "acucar": pedido["acucar"],
        "status": pedido["status"],
        "preco": pedido["preco"],
        "creditoRestante": maquina.credito,
        "previsaoTermino": previsao_iso,
    }


@app.get("/pedidos/{pedido_id}")
def consultar_pedido(pedido_id: int):
    """Consulta os dados e o status atualizado de um pedido."""
    pedido = maquina.consultar_pedido(pedido_id)
    repositorio.salvar(maquina)
    return {
        "id": pedido["id"],
        "produto": pedido["produto"],
        "acucar": pedido["acucar"],
        "preco": pedido["preco"],
        "status": pedido["status"],
    }


@app.post("/pedidos/{pedido_id}/cancelar")
def cancelar_pedido(pedido_id: int):
    """Cancela o pedido em preparo e estorna o valor ao crédito."""
    pedido = maquina.cancelar_pedido_por_id(pedido_id)
    repositorio.salvar(maquina)
    return {
        "id": pedido["id"],
        "produto": pedido["produto"],
        "status": pedido["status"],
        "creditoRestante": maquina.credito,
    }


@app.post("/troco")
def pedir_troco():
    """Devolve o crédito restante e zera o saldo da máquina."""
    valor_devolvido = maquina.devolver_troco()
    repositorio.salvar(maquina)
    return {"valorDevolvido": valor_devolvido, "credito": maquina.credito}
