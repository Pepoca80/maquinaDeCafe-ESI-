"""Camada de persistência da máquina de café via SQLAlchemy (Padrão Repository)."""

from sqlalchemy import Column, Float, Integer, String, create_engine
from sqlalchemy.orm import declarative_base, sessionmaker
from maquina import (
    EstadoAguardandoLimpeza,
    EstadoManutencao,
    EstadoPreparando,
    EstadoPronta,
    MaquinaCafe,
)

Base = declarative_base()

MAPA_ESTADOS = {
    "EstadoPronta": EstadoPronta,
    "EstadoPreparando": EstadoPreparando,
    "EstadoAguardandoLimpeza": EstadoAguardandoLimpeza,
    "EstadoManutencao": EstadoManutencao,
}


class EstadoMaquinaModel(Base):
    """Modelo relacional que persiste o estado e os reservatórios da máquina."""

    __tablename__ = "estado_maquina"

    id = Column(Integer, primary_key=True)
    estado = Column(String, nullable=False)
    credito = Column(Float, nullable=False)
    previsao_termino = Column(Float, nullable=True)
    contador_preparos = Column(Integer, nullable=False)
    pedido_atual_id = Column(Integer, nullable=True)
    agua = Column(Integer, nullable=False)
    cafe = Column(Integer, nullable=False)
    leite = Column(Integer, nullable=False)
    chocolate = Column(Integer, nullable=False)
    acucar = Column(Integer, nullable=False)
    copos = Column(Integer, nullable=False)


class PedidoModel(Base):
    """Modelo relacional que armazena o histórico de pedidos."""

    __tablename__ = "pedidos"

    id = Column(Integer, primary_key=True)
    produto = Column(String, nullable=False)
    acucar = Column(Integer, nullable=False)
    preco = Column(Float, nullable=False)
    status = Column(String, nullable=False)
    previsao_termino = Column(Float, nullable=True)
    criado_em = Column(Float, nullable=False)


class PrecoModel(Base):
    """Modelo relacional que guarda o preço atual de cada bebida (RN10)."""

    __tablename__ = "precos"

    produto = Column(String, primary_key=True)
    preco = Column(Float, nullable=False)


class MaquinaRepositorio:
    """Encapsula leitura e gravação da máquina e dos pedidos em banco SQL."""

    def __init__(self, db_url="sqlite:///maquina_cafe.db"):
        self.engine = create_engine(
            db_url, connect_args={"check_same_thread": False})
        Base.metadata.create_all(self.engine)
        self.session_local = sessionmaker(bind=self.engine)

    def carregar(self) -> MaquinaCafe:
        """Reconstrói a instância de MaquinaCafe a partir do banco de dados."""
        with self.session_local() as session:
            registro = session.get(EstadoMaquinaModel, 1)
            if not registro:
                maquina = MaquinaCafe()
                self.salvar(maquina)
                return maquina

            maquina = MaquinaCafe()
            maquina.credito = registro.credito
            maquina.previsao_termino = registro.previsao_termino
            maquina.contador_preparos = registro.contador_preparos
            maquina.pedido_atual_id = registro.pedido_atual_id
            maquina.estoque = {
                "agua": registro.agua,
                "cafe": registro.cafe,
                "leite": registro.leite,
                "chocolate": registro.chocolate,
                "acucar": registro.acucar,
                "copos": registro.copos,
            }
            classe_estado = MAPA_ESTADOS.get(registro.estado, EstadoPronta)
            maquina.mudar_estado(classe_estado(maquina))

            for registro_preco in session.query(PrecoModel).all():
                maquina.precos[registro_preco.produto] = registro_preco.preco

            pedidos_db = session.query(
                PedidoModel).order_by(PedidoModel.id).all()
            for pedido in pedidos_db:
                maquina.pedidos[pedido.id] = {
                    "id": pedido.id,
                    "produto": pedido.produto,
                    "acucar": pedido.acucar,
                    "preco": pedido.preco,
                    "status": pedido.status,
                    "previsao_termino": pedido.previsao_termino,
                    "criado_em": pedido.criado_em,
                }
            maquina.proximo_pedido_id = max(
                maquina.pedidos.keys(), default=0) + 1
            return maquina

    def salvar(self, maquina: MaquinaCafe):
        """Persiste o estado atual, reservatórios e pedidos da máquina."""
        with self.session_local() as session:
            registro = session.get(EstadoMaquinaModel, 1)
            if not registro:
                registro = EstadoMaquinaModel(id=1)
                session.add(registro)

            registro.estado = type(maquina.estado).__name__
            registro.credito = maquina.credito
            registro.previsao_termino = maquina.previsao_termino
            registro.contador_preparos = maquina.contador_preparos
            registro.pedido_atual_id = maquina.pedido_atual_id
            registro.agua = maquina.estoque["agua"]
            registro.cafe = maquina.estoque["cafe"]
            registro.leite = maquina.estoque["leite"]
            registro.chocolate = maquina.estoque["chocolate"]
            registro.acucar = maquina.estoque["acucar"]
            registro.copos = maquina.estoque["copos"]

            for produto, preco in maquina.precos.items():
                session.merge(PrecoModel(produto=produto, preco=preco))

            for pedido_id, dados in maquina.pedidos.items():
                pedido_db = session.get(PedidoModel, pedido_id)
                if not pedido_db:
                    pedido_db = PedidoModel(
                        id=pedido_id,
                        produto=dados["produto"],
                        acucar=dados["acucar"],
                        preco=dados["preco"],
                        status=dados["status"],
                        previsao_termino=dados["previsao_termino"],
                        criado_em=dados["criado_em"],
                    )
                    session.add(pedido_db)
                else:
                    pedido_db.status = dados["status"]
                    pedido_db.previsao_termino = dados["previsao_termino"]

            session.commit()

    def fechar(self):
        """Encerra o pool de conexões do mecanismo SQLAlchemy."""
        self.engine.dispose()
