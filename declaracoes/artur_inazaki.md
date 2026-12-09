# Declaração de contribuição individual

**Aluno:** Artur Daichi Gonçalves Inazaki (GitHub: arturd05)

Implementei a autenticação do operador por token (RN11) e a consulta de estoque com alertas de nível baixo: as rotas `POST /operador/login` e `GET /operador/estoque`, a dependência `exige_operador` (reutilizável nas demais rotas de operador), a constante `NIVEL_BAIXO` e o método `niveis_estoque()` no domínio. Escrevi 5 testes automatizados, incluindo um de valor-limite, o que levou a suíte de 25 para 30 testes, com 94% de cobertura e pylint 9,88/10. Criei o `.gitignore` e integrei o trabalho pelo Pull Request nº 1 (commit `d562e3f`, merge `322e17a`).

Usei o assistente Claude (Anthropic) como apoio na análise do repositório, na geração do código de referência e na resolução de erros de ambiente. Digitei o código, executei os testes, corrigi os erros que apareceram e fiz a integração no repositório. Não implementei as rotas de manutenção, limpeza, reabastecimento, alteração de preço (RN10) nem o relatório de vendas (RN12).
