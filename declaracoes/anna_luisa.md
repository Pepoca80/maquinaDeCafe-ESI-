# Declaração de contribuição individual

Aluna: Anna Luísa Henriques e Silva (Nº USP 14677381)

Implementei a alteração de preço (RN10) e o relatório de vendas (RN12): as rotas `PUT /operador/produtos/{produto_id}/preco` e `GET /operador/relatorio`, protegidas por token; os métodos `alterar_preco` e `relatorio_vendas` no domínio; a persistência dos preços (tabela `precos`) e da data de criação dos pedidos (coluna `criado_em`). Adicionei 17 testes automatizados em `test_operador.py`, incluindo valores-limite de preço e filtros de período, o que levou a suíte de 37 para 54 testes, com 97% de cobertura e pylint 9,95/10, e atualizei o README.

Usei o assistente Claude (Anthropic) para analisar o repositório e sugerir novas funcionalidades e testes. Revisei as alterações, executei os testes localmente e fiz a integração no repositório.
