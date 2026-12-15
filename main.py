"""Camada de API REST (FastAPI) para controle da máquina de café."""
import os
import secrets
from datetime import date, datetime
from typing import Optional
from fastapi import Depends, FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel
from maquina import CARDAPIO, ErroMaquina
from repositorio import MaquinaRepositorio

app = FastAPI(title="API Máquina de Café", version="1.0.0")

repositorio = MaquinaRepositorio()
maquina = repositorio.carregar()


class CreditoRequest(BaseModel):
    """Payload de entrada para inserção de crédito."""

    valor: float


class LoginRequest(BaseModel):
    """Payload de entrada para autenticação do operador."""

    usuario: str
    senha: str


class ReabastecerRequest(BaseModel):
    """Payload de entrada para reposição de insumo pelo operador."""

    item: str
    quantidade: int


class PrecoRequest(BaseModel):
    """Payload de entrada para alteração de preço pelo operador."""

    preco: float


class NaoAutorizado(Exception):
    """Token do operador ausente ou inválido (RN11)."""


TOKENS_OPERADOR = set()
bearer = HTTPBearer(auto_error=False)


def exige_operador(
    credenciais: Optional[HTTPAuthorizationCredentials] = Depends(bearer),
):
    """Dependência que bloqueia rotas de operador sem token válido."""
    if credenciais is None or credenciais.credentials not in TOKENS_OPERADOR:
        raise NaoAutorizado("Token ausente ou inválido.")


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

# Pedidos recusados porque a máquina está bloqueada para o cliente (HTTP 503).
# As demais mensagens com "manutenção" são operações do operador feitas no
# estado errado (HTTP 409).
MENSAGENS_INDISPONIVEL = {
    "Máquina em manutenção.", "Máquina aguardando limpeza."}


def nome_estado():
    """Nome do estado atual no formato da API (ex.: EstadoManutencao -> MANUTENCAO)."""
    return type(maquina.estado).__name__.replace("Estado", "").upper()


@app.exception_handler(NaoAutorizado)
async def nao_autorizado_handler(_request: Request, exc: NaoAutorizado):
    """Converte falha de autenticação do operador em HTTP 401."""
    return JSONResponse(
        status_code=401, content={"erro": "NAO_AUTORIZADO", "mensagem": str(exc)}
    )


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
    if msg in MENSAGENS_INDISPONIVEL:
        return JSONResponse(
            status_code=503, content={"erro": "MAQUINA_INDISPONIVEL", "mensagem": msg}
        )
    if "preparando outra bebida" in msg or "não está em preparo" in msg:
        return JSONResponse(
            status_code=409, content={"erro": "MAQUINA_OCUPADA", "mensagem": msg}
        )
    if "manutenção" in msg:
        return JSONResponse(
            status_code=409, content={"erro": "ESTADO_INVALIDO", "mensagem": msg}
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
                "preco": maquina.precos[nome],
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
        "estado": nome_estado(),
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


@app.post("/operador/login")
def login_operador(req: LoginRequest):
    """Autentica o operador (credenciais por variável de ambiente) e devolve o token."""
    usuario = os.environ.get("OPERADOR_USUARIO", "operador")
    senha = os.environ.get("OPERADOR_SENHA", "operador123")
    usuario_ok = secrets.compare_digest(req.usuario.encode(), usuario.encode())
    senha_ok = secrets.compare_digest(req.senha.encode(), senha.encode())
    if not (usuario_ok and senha_ok):
        raise NaoAutorizado("Usuário ou senha inválidos.")
    token = secrets.token_urlsafe(32)
    TOKENS_OPERADOR.add(token)
    return {"token": token}


@app.get("/operador/estoque", dependencies=[Depends(exige_operador)])
def consultar_estoque():
    """Retorna o nível de cada reservatório e os alertas de nível baixo."""
    return {"reservatorios": maquina.niveis_estoque()}


@app.post("/operador/manutencao/entrar", dependencies=[Depends(exige_operador)])
def entrar_manutencao():
    """Coloca a máquina em manutenção (RN08); recusa durante um preparo em andamento."""
    maquina.estado.atualizar_status()
    maquina.estado.entrar_manutencao()
    repositorio.salvar(maquina)
    return {"estado": nome_estado()}


@app.post("/operador/manutencao/sair", dependencies=[Depends(exige_operador)])
def sair_manutencao():
    """Retira a máquina da manutenção; sem limpeza após 30 preparos, segue bloqueada (RN07)."""
    maquina.estado.sair_manutencao()
    repositorio.salvar(maquina)
    return {"estado": nome_estado(), "contadorPreparos": maquina.contador_preparos}


@app.post("/operador/limpeza", dependencies=[Depends(exige_operador)])
def registrar_limpeza():
    """Registra a limpeza e zera o contador de preparos (RN07); só em manutenção."""
    maquina.estado.registrar_limpeza()
    repositorio.salvar(maquina)
    return {"estado": nome_estado(), "contadorPreparos": maquina.contador_preparos}


@app.post("/operador/reabastecer", dependencies=[Depends(exige_operador)])
def reabastecer(req: ReabastecerRequest):
    """Repõe um insumo sem ultrapassar a capacidade máxima (RN09); só em manutenção."""
    maquina.reabastecer(req.item, req.quantidade)
    repositorio.salvar(maquina)
    return {
        "item": req.item,
        "atual": maquina.estoque[req.item],
        "capacidade": maquina.capacidade_maxima[req.item],
    }


@app.put("/operador/produtos/{produto_id}/preco", dependencies=[Depends(exige_operador)])
def alterar_preco(produto_id: int, req: PrecoRequest):
    """Altera o preço de uma bebida do cardápio (RN10)."""
    bebida = MAPA_PRODUTOS.get(produto_id)
    if not bebida:
        raise ValueError("Bebida inexistente.")
    maquina.alterar_preco(bebida, req.preco)
    repositorio.salvar(maquina)
    return {"id": produto_id, "nome": bebida, "preco": maquina.precos[bebida]}


@app.get("/operador/relatorio", dependencies=[Depends(exige_operador)])
def relatorio_vendas(inicio: Optional[date] = None, fim: Optional[date] = None):
    """Vendas e faturamento por período, datas no formato AAAA-MM-DD (RN12)."""
    return {"inicio": inicio, "fim": fim, **maquina.relatorio_vendas(inicio, fim)}
