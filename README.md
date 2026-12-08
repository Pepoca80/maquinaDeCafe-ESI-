# API REST - Máquina de Café Automática

Back-end em Python (FastAPI) desenvolvido para a disciplina de **Engenharia de Sistemas de Informação (ESI)** da EACH-USP. A API simula a lógica de operação, controle de estoque, pagamento, preparo e persistência de uma máquina de café automática, com foco em arquitetura limpa, testes automatizados e análise estática de código.

## Tecnologias Utilizadas

* **Python 3.10+**
* **FastAPI** e **Uvicorn** (camada HTTP e documentação automática OpenAPI/Swagger)
* **Pydantic** (validação de payloads de entrada)
* **SQLAlchemy** com **SQLite** (persistência relacional)
* **Pytest**, **pytest-cov** e **httpx** (testes unitários, testes de integração e cobertura)
* **Pylint** (análise estática e métricas de qualidade)

## Estrutura do Projeto

```text
.
├── main.py            # Camada de API (endpoints FastAPI e exception handlers)
├── maquina.py         # Camada de domínio (MaquinaCafe, CARDAPIO, ErroMaquina e padrão State)
├── repositorio.py     # Camada de persistência (padrão Repository com SQLAlchemy/SQLite)
├── test_maquina.py    # 18 testes unitários das regras de negócio e transições de estado
├── test_api.py        # 7 testes de integração HTTP e validação de persistência
└── maquina_cafe.db    # Banco SQLite gerado automaticamente na primeira execução
```

## Como Executar

1. **Crie e ative o ambiente virtual:**

```bash
python -m venv venv
```

* Windows (PowerShell):
```powershell
.\venv\Scripts\Activate.ps1
```

* Linux/macOS:
```bash
source venv/bin/activate
```

2. **Instale as dependências:**

```bash
pip install fastapi uvicorn sqlalchemy pytest pytest-cov httpx pylint
```

3. **Inicie o servidor da API:**

```bash
uvicorn main:app --reload
```

4. **Acesse a documentação interativa (Swagger UI):**

Abra `http://127.0.0.1:8000/docs` no navegador para inspecionar os schemas e testar os endpoints.

## Como Testar e Verificar Qualidade

* **Executar toda a suíte de testes:**

```bash
pytest
```

* **Executar testes com relatório de cobertura:**

```bash
pytest --cov=maquina --cov=repositorio --cov=main --cov-report=term-missing
```

* **Executar análise estática de código:**

```bash
pylint maquina.py repositorio.py main.py
```

## Endpoints Disponíveis

| Método | Rota | Descrição |
| :--- | :--- | :--- |
| `GET` | `/produtos` | Lista o cardápio (IDs 1 a 5), preço, tempo de preparo e disponibilidade em tempo real |
| `GET` | `/status` | Retorna o estado atual da máquina e o crédito disponível |
| `POST` | `/credito` | Insere crédito (aceita R$ 0,50, 1,00, 2,00, 5,00, 10,00 e 20,00; teto de R$ 50,00) |
| `POST` | `/pedidos` | Cria pedido (`produtoId` 1 a 5 e `acucar` 0 a 3), debita saldo/insumos e inicia preparo |
| `GET` | `/pedidos/{pedido_id}` | Consulta dados e status atualizado do pedido (`EM_PREPARO`, `CONCLUIDO` ou `CANCELADO`) |
| `POST` | `/pedidos/{pedido_id}/cancelar` | Cancela pedido em preparo, estorna o valor ao crédito e mantém os insumos consumidos |
| `POST` | `/troco` | Devolve todo o crédito restante e zera o saldo da máquina |

### Cardápio (IDs)

| ID | Bebida | Tempo de Preparo | Preço |
| :---: | :--- | :---: | :---: |
| 1 | Café expresso | 5 s | R$ 4,00 |
| 2 | Café longo | 8 s | R$ 4,50 |
| 3 | Café com leite | 10 s | R$ 6,00 |
| 4 | Cappuccino | 12 s | R$ 6,50 |
| 5 | Chocolate quente | 12 s | R$ 7,00 |

### Mapeamento de Erros HTTP

* **400 Bad Request:** valor de crédito não aceito, limite de crédito excedido ou açúcar fora do intervalo de 0 a 3.
* **402 Payment Required:** crédito insuficiente para a bebida selecionada.
* **404 Not Found:** bebida ou pedido inexistente.
* **409 Conflict:** estoque insuficiente, máquina ocupada em preparo ou tentativa de cancelar pedido fora de preparo.
* **503 Service Unavailable:** máquina em modo `MANUTENCAO` ou `AGUARDANDO_LIMPEZA`.

## Decisões Técnicas e Arquitetura

* **Separação em Três Camadas:** `main.py` concentra roteamento e tradução HTTP; `maquina.py` encapsula todas as regras de negócio sem dependência de framework web ou banco; `repositorio.py` isola o acesso a dados via ORM.
* **Padrão State (`maquina.py`):** a interface `EstadoMaquina` e suas implementações (`EstadoPronta`, `EstadoPreparando`, `EstadoAguardandoLimpeza`, `EstadoManutencao`) eliminam blocos condicionais extensos e isolam as permissões de cada estado.
* **Padrão Repository (`repositorio.py`):** a classe `MaquinaRepositorio` persiste e reconstrói estado, saldo, reservatórios e histórico de pedidos em SQLite (`estado_maquina` e `pedidos`), garantindo sobrevivência entre reinicializações da API.
* **Controle de Tempo sem Bloqueio (RN04):** o término do preparo é calculado via timestamp (`previsao_termino`) e verificado sob demanda em `atualizar_status()`, evitando o uso de `time.sleep()` na thread do servidor.
* **Exceção Customizada de Domínio (`ErroMaquina`):** separa violações de estado de exceções inesperadas do servidor, permitindo mapeamento explícito via exception handlers no FastAPI.
* **Recorte de Escopo:** seguindo a orientação do enunciado de priorizar qualidade, testes e código limpo dentro do prazo, optou-se por não expor na camada HTTP as rotas administrativas autenticadas (`/operador/*`, RN11) e o relatório de vendas por período (RN12). As regras de domínio para manutenção, limpeza obrigatória a cada 30 preparos (RN07/RN08) e reabastecimento estrito (RN09) permanecem implementadas e cobertas por testes unitários em `maquina.py`.

## Métricas de Qualidade

* **Testes Automatizados:** 25/25 aprovados (18 unitários em `test_maquina.py` e 7 de integração em `test_api.py`).
* **Cobertura de Código (`pytest-cov`):** **94%** global (meta mínima: 75%) — `repositorio.py`: 100%, `main.py`: 99%, `maquina.py`: 89%.
* **Análise Estática (`pylint`):** **9,87/10** (evolução a partir de 8,31/10 após refatoração, com zero erros, zero alertas e zero violações de convenção).

## Integrantes

* Rafael de Sousa Muniz
* Pedro Henrique Chaves Lopo 
* Artur Daichi Gonçalves Inazaki
* Anna Luísa Henriques
* Samuel Braz
