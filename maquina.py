"""Módulo de domínio da máquina de café automática (Padrão State)."""

import time
from abc import ABC, abstractmethod
from datetime import date

CARDAPIO = {
    "Café expresso": {
        "agua": 40, "cafe": 8, "leite": 0, "chocolate": 0, "tempo": 5, "preco": 4.00
    },
    "Café longo": {
        "agua": 120, "cafe": 8, "leite": 0, "chocolate": 0, "tempo": 8, "preco": 4.50
    },
    "Café com leite": {
        "agua": 40, "cafe": 8, "leite": 150, "chocolate": 0, "tempo": 10, "preco": 6.00
    },
    "Cappuccino": {
        "agua": 40, "cafe": 8, "leite": 100, "chocolate": 5, "tempo": 12, "preco": 6.50
    },
    "Chocolate quente": {
        "agua": 50, "cafe": 0, "leite": 120, "chocolate": 30, "tempo": 12, "preco": 7.00
    },
}

NIVEL_BAIXO = {
    "agua": 400, "cafe": 100, "leite": 200,
    "chocolate": 80, "acucar": 60, "copos": 10,
}

class ErroMaquina(Exception):
    """Exceção base para violações de estado ou operação da máquina."""


class MaquinaCafe:
    """Representa a máquina de café, seus reservatórios, saldo e estado atual."""

    def __init__(self):
        self.estado = EstadoPronta(self)
        self.credito = 0.0
        self.previsao_termino = None
        self.contador_preparos = 0
        self.pedidos = {}
        self.pedido_atual_id = None
        self.proximo_pedido_id = 1
        self.precos = {nome: dados["preco"] for nome, dados in CARDAPIO.items()}
        self.estoque = {
            "agua": 2000, "cafe": 500, "leite": 1000,
            "chocolate": 400, "acucar": 300, "copos": 50
        }
        self.capacidade_maxima = {
            "agua": 2000, "cafe": 500, "leite": 1000,
            "chocolate": 400, "acucar": 300, "copos": 50
        }

    def mudar_estado(self, novo_estado):
        """Atualiza o estado operacional corrente da máquina."""
        self.estado = novo_estado

    def inserir_credito(self, valor):
        """Adiciona crédito válido ao saldo respeitando o teto de R$ 50,00 (RN01)."""
        valores_aceitos = [0.50, 1.00, 2.00, 5.00, 10.00, 20.00]
        if valor not in valores_aceitos:
            raise ValueError("Valor não aceito.")
        if self.credito + valor > 50.00:
            raise ValueError("Crédito limite excedido.")
        self.credito += valor

    def alterar_preco(self, bebida, preco):
        """Altera o preço de uma bebida para um valor maior que zero (RN10)."""
        if bebida not in self.precos:
            raise ValueError("Bebida inexistente.")
        if not 0 < preco < float("inf"):
            raise ValueError("Preço deve ser maior que zero.")
        if round(preco, 2) != preco:
            raise ValueError("Preço deve ter no máximo duas casas decimais.")
        self.precos[bebida] = preco

    def relatorio_vendas(self, inicio=None, fim=None):
        """Quantidade vendida e faturamento no período, sem cancelados (RN12)."""
        if inicio and fim and inicio > fim:
            raise ValueError("Período inválido: início posterior ao fim.")
        vendas = {nome: {"quantidade": 0, "faturamento": 0.0} for nome in CARDAPIO}
        for pedido in self.pedidos.values():
            dia = date.fromtimestamp(pedido["criado_em"])
            fora = (inicio and dia < inicio) or (fim and dia > fim)
            if fora or pedido["status"] == "CANCELADO":
                continue
            venda = vendas[pedido["produto"]]
            venda["quantidade"] += 1
            venda["faturamento"] = round(venda["faturamento"] + pedido["preco"], 2)
        return {
            "quantidadeTotal": sum(v["quantidade"] for v in vendas.values()),
            "faturamentoTotal": round(sum(v["faturamento"] for v in vendas.values()), 2),
            "porBebida": [{"produto": nome, **venda} for nome, venda in vendas.items()],
        }

    def devolver_troco(self):
        """Devolve todo o crédito disponível e zera o saldo (RN06)."""
        valor_devolvido = self.credito
        self.credito = 0.0
        return valor_devolvido

    def tem_estoque_suficiente(self, bebida, acucar=0):
        """Verifica se há insumos, açúcar e copos suficientes para a bebida."""
        if bebida not in CARDAPIO:
            return False
        receita = CARDAPIO[bebida]
        necessidades = {
            "agua": receita["agua"],
            "cafe": receita["cafe"],
            "leite": receita["leite"],
            "chocolate": receita["chocolate"],
            "acucar": acucar * 5,
            "copos": 1,
        }
        return all(self.estoque[item] >= qtd for item, qtd in necessidades.items())

    def produto_disponivel(self, bebida):
        """Informa se a bebida pode ser preparada com o estoque atual (RN10)."""
        return self.tem_estoque_suficiente(bebida, 0)

    def niveis_estoque(self):
        """Lista cada reservatório com nível atual, capacidade e alerta de nível baixo."""
        return [
            {
                "item": item,
                "atual": atual,
                "capacidade": self.capacidade_maxima[item],
                "nivelBaixo": atual < NIVEL_BAIXO[item],
            }
            for item, atual in self.estoque.items()
        ]

    def consultar_pedido(self, pedido_id):
        """Atualiza o status da máquina e retorna os dados do pedido."""
        self.estado.atualizar_status()
        if pedido_id not in self.pedidos:
            raise ValueError("Pedido inexistente.")
        return self.pedidos[pedido_id]

    def cancelar_pedido_por_id(self, pedido_id):
        """Cancela um pedido caso ele esteja atualmente em preparo (RN05)."""
        self.estado.atualizar_status()
        if pedido_id not in self.pedidos:
            raise ValueError("Pedido inexistente.")
        if self.pedido_atual_id != pedido_id:
            raise ErroMaquina("Pedido não está em preparo.")
        self.estado.cancelar_pedido()
        return self.pedidos[pedido_id]

    def reabastecer(self, item, quantidade):
        """Repõe insumo em manutenção sem ultrapassar a capacidade máxima (RN09)."""
        if type(self.estado).__name__ != "EstadoManutencao":
            raise ErroMaquina("Reabastecimento apenas em manutenção.")
        if item not in self.estoque:
            raise ValueError("Item de estoque inexistente.")
        if quantidade <= 0:
            raise ValueError("Quantidade deve ser maior que zero.")
        if self.estoque[item] + quantidade > self.capacidade_maxima[item]:
            raise ValueError("Reabastecimento acima da capacidade máxima.")
        self.estoque[item] += quantidade


class EstadoMaquina(ABC):
    """Interface base do padrão State para os estados da máquina."""

    def __init__(self, maquina: MaquinaCafe):
        self.maquina = maquina

    @abstractmethod
    def fazer_pedido(self, bebida, acucar):
        """Registra um novo pedido conforme o estado atual."""

    @abstractmethod
    def cancelar_pedido(self):
        """Cancela o pedido em andamento, se permitido."""

    @abstractmethod
    def atualizar_status(self):
        """Atualiza transições dependentes de tempo."""

    @abstractmethod
    def entrar_manutencao(self):
        """Coloca a máquina em modo de manutenção."""

    @abstractmethod
    def sair_manutencao(self):
        """Retira a máquina do modo de manutenção."""

    @abstractmethod
    def registrar_limpeza(self):
        """Registra a conclusão do ciclo de limpeza."""


class EstadoPronta(EstadoMaquina):
    """Estado operacional normal: aceita pedidos e transição para manutenção."""

    def fazer_pedido(self, bebida, acucar):
        if acucar < 0 or acucar > 3:
            raise ValueError("Açúcar deve ser de 0 a 3 porções.")

        if bebida not in CARDAPIO:
            raise ValueError("Bebida inexistente.")

        receita = CARDAPIO[bebida]

        preco = self.maquina.precos[bebida]

        if self.maquina.credito < preco:
            raise ValueError("Crédito insuficiente.")

        if not self.maquina.tem_estoque_suficiente(bebida, acucar):
            raise ValueError("Estoque insuficiente.")

        self.maquina.estoque["agua"] -= receita["agua"]
        self.maquina.estoque["cafe"] -= receita["cafe"]
        self.maquina.estoque["leite"] -= receita["leite"]
        self.maquina.estoque["chocolate"] -= receita["chocolate"]
        self.maquina.estoque["acucar"] -= acucar * 5
        self.maquina.estoque["copos"] -= 1
        self.maquina.credito = round(self.maquina.credito - preco, 2)
        self.maquina.contador_preparos += 1

        agora = time.time()
        previsao = agora + receita["tempo"]
        pedido_id = self.maquina.proximo_pedido_id
        self.maquina.proximo_pedido_id += 1
        self.maquina.pedidos[pedido_id] = {
            "id": pedido_id,
            "produto": bebida,
            "acucar": acucar,
            "preco": preco,
            "criado_em": agora,
            "status": "EM_PREPARO",
            "previsao_termino": previsao,
        }
        self.maquina.pedido_atual_id = pedido_id
        self.maquina.previsao_termino = previsao
        self.maquina.mudar_estado(EstadoPreparando(self.maquina))
        return "Pedido em preparo"

    def cancelar_pedido(self):
        raise ErroMaquina("Nenhum pedido em preparo para cancelar.")

    def atualizar_status(self):
        pass

    def entrar_manutencao(self):
        self.maquina.mudar_estado(EstadoManutencao(self.maquina))
        return "Máquina em manutenção"

    def sair_manutencao(self):
        raise ErroMaquina("A máquina não está em manutenção.")

    def registrar_limpeza(self):
        raise ErroMaquina("Limpeza só pode ser registrada em manutenção.")


class EstadoPreparando(EstadoMaquina):
    """Estado de preparo: bloqueia novos pedidos e permite cancelamento."""

    def atualizar_status(self):
        if self.maquina.previsao_termino and time.time() >= self.maquina.previsao_termino:
            if self.maquina.pedido_atual_id in self.maquina.pedidos:
                self.maquina.pedidos[self.maquina.pedido_atual_id]["status"] = "CONCLUIDO"
            self.maquina.pedido_atual_id = None
            self.maquina.previsao_termino = None
            if self.maquina.contador_preparos >= 30:
                self.maquina.mudar_estado(
                    EstadoAguardandoLimpeza(self.maquina))
            else:
                self.maquina.mudar_estado(EstadoPronta(self.maquina))

    def fazer_pedido(self, bebida, acucar):
        self.atualizar_status()
        if type(self.maquina.estado).__name__ == "EstadoPronta":
            return self.maquina.estado.fazer_pedido(bebida, acucar)
        raise ErroMaquina("A máquina está preparando outra bebida.")

    def cancelar_pedido(self):
        self.atualizar_status()
        if type(self.maquina.estado).__name__ != "EstadoPreparando":
            raise ErroMaquina("Nenhum pedido em preparo para cancelar.")

        if self.maquina.pedido_atual_id in self.maquina.pedidos:
            pedido = self.maquina.pedidos[self.maquina.pedido_atual_id]
            pedido["status"] = "CANCELADO"
            self.maquina.credito = round(self.maquina.credito + pedido["preco"], 2)
            self.maquina.contador_preparos = max(
                0, self.maquina.contador_preparos - 1)
            self.maquina.pedido_atual_id = None

        self.maquina.previsao_termino = None
        self.maquina.mudar_estado(EstadoPronta(self.maquina))
        return "Pedido cancelado"

    def entrar_manutencao(self):
        raise ErroMaquina(
            "Não é possível entrar em manutenção durante o preparo.")

    def sair_manutencao(self):
        raise ErroMaquina("A máquina não está em manutenção.")

    def registrar_limpeza(self):
        raise ErroMaquina("Limpeza só pode ser registrada em manutenção.")


class EstadoAguardandoLimpeza(EstadoMaquina):
    """Estado de bloqueio após 30 preparos aguardando entrada em manutenção."""

    def fazer_pedido(self, bebida, acucar):
        raise ErroMaquina("Máquina aguardando limpeza.")

    def cancelar_pedido(self):
        raise ErroMaquina("Nenhum pedido em preparo.")

    def atualizar_status(self):
        pass

    def entrar_manutencao(self):
        self.maquina.mudar_estado(EstadoManutencao(self.maquina))
        return "Máquina em manutenção"

    def sair_manutencao(self):
        raise ErroMaquina("A máquina não está em manutenção.")

    def registrar_limpeza(self):
        raise ErroMaquina("Limpeza só pode ser registrada em manutenção.")


class EstadoManutencao(EstadoMaquina):
    """Estado exclusivo do operador para limpeza e reabastecimento."""

    def fazer_pedido(self, bebida, acucar):
        raise ErroMaquina("Máquina em manutenção.")

    def cancelar_pedido(self):
        raise ErroMaquina("Nenhum pedido em preparo.")

    def atualizar_status(self):
        pass

    def entrar_manutencao(self):
        raise ErroMaquina("A máquina já está em manutenção.")

    def sair_manutencao(self):
        if self.maquina.contador_preparos >= 30:
            self.maquina.mudar_estado(EstadoAguardandoLimpeza(self.maquina))
        else:
            self.maquina.mudar_estado(EstadoPronta(self.maquina))
        return "Saiu da manutenção"

    def registrar_limpeza(self):
        self.maquina.contador_preparos = 0
        return "Limpeza registrada"
