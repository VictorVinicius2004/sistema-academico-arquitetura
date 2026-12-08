## ADR-002: Autenticação Stateless com JWT (HS256) e Validação em Duas Camadas

### Status
Aceito

### Contexto
O EventHub é composto por 7 serviços distribuídos (API Gateway, serviços SOA e microsserviços) que precisam autenticar usuários e aplicar controle de acesso baseado em papéis (`admin`, `organizador` e `participante`). Era necessário definir um mecanismo de autenticação que não exigisse sessões armazenadas em memória no servidor nem consultas constantes ao banco do Serviço de Identidade a cada requisição interna.

### Decisão
Adotar tokens JWT (JSON Web Token) assinados com o algoritmo simétrico **HS256**, utilizando a chave secreta compartilhada `JWT_SECRET` (mínimo de 32 caracteres) configurada via variável de ambiente em todos os serviços.

1. **Emissão:** realizada exclusivamente pelo Serviço de Identidade (`POST /auth/login`), gerando um token com validade de 24 horas contendo os campos `sub` (string), `nome`, `email`, `papel` e `exp`.
2. **Propagação:** o cliente envia o cabeçalho `Authorization: Bearer <token>` ao API Gateway, que o repassa intacto aos serviços de destino e nas chamadas internas entre serviços.
3. **Validação em duas camadas:**
   - **API Gateway:** verifica a presença, assinatura e expiração do token na entrada, bloqueando requisições inválidas com HTTP `401 Unauthorized`.
   - **Serviços internos:** validam a permissão do perfil (`papel`) por meio do decorator compartilhado `@requer_papel` (`comum/auth.py`), retornando HTTP `403 Forbidden` quando o perfil não tem autorização.

### Alternativas Consideradas
- **Sessão centralizada em banco ou cache (ex.: Redis):** descartada por adicionar estado ao API Gateway e exigir uma consulta de rede extra a cada requisição recebida.
- **Introspecção via chamada HTTP ao Serviço de Identidade:** descartada por criar um gargalo de desempenho e ponto único de falha na comunicação interna entre os microsserviços.
- **Assinatura assimétrica (RS256):** descartada por introduzir complexidade desnecessária de geração e rotação de pares de chaves pública/privada para o escopo do projeto.

### Consequências
- **Positivas:** Arquitetura totalmente *stateless*; o API Gateway permanece leve e sem banco de dados; serviços como o Orquestrador e o `ms-certificados` extraem `nome` e `email` diretamente do payload do token sem precisar consultar o Serviço de Identidade.
- **Negativas / Riscos:** **O token não pode ser revogado antes de expirar** — caso um usuário seja excluído ou tenha seu perfil alterado no banco `identidade.db`, ele continuará com acesso válido até o vencimento do timestamp `exp` (24 horas). Além disso, o vazamento da `JWT_SECRET` comprometeria a assinatura de todos os serviços simultaneamente.

---

## ADR-011: Certificado como Página da Interface

### Status
Aceito

### Contexto
Na versão simplificada do EventHub, os certificados deixam de ser pedidos pelo participante e passam a nascer só no encerramento da atividade: o Orquestrador chama `POST /certificados/lote` com os presentes (tipo `participante`) e o palestrante (tipo `palestrante`). O participante precisa ver, imprimir e guardar o certificado, e qualquer pessoa precisa conseguir conferir se ele é verdadeiro. O prazo do projeto é de cerca de uma semana, e a arquitetura completa previa gerar um PDF no servidor com `reportlab` e guardá-lo num volume de arquivos.

### Decisão
O certificado é uma **página da interface web**, e não um arquivo gerado no servidor.

1. **Dados:** o `ms-certificados` guarda só os dados do certificado (código, nome, tipo, títulos da atividade e do evento, carga horária e datas). Os títulos e o nome são copiados no momento da emissão (ADR-003), para que a página e a validação não precisem chamar outros serviços.
2. **Página:** a rota `/certificado/{codigo}` da interface busca `GET /certificados/{codigo}` (só o dono do certificado recebe os dados; outra pessoa recebe `403`) e monta o texto do contrato (seção 8.4). O botão "Imprimir / salvar PDF" chama `window.print()`, e um CSS `@media print` esconde o menu e os botões.
3. **Validação pública:** o rodapé traz o código e o endereço `/validar/{codigo}`. A rota `GET /certificados/validar/{codigo}` é pública (o API Gateway não exige token) e não devolve e-mail nem IDs.
4. **Código:** `EH-` seguido de 8 letras maiúsculas e dígitos sorteados com `secrets.choice`. O certificado é único por (`usuario_id`, `atividade_id`, `tipo`), então repetir o encerramento devolve o certificado existente em `ja_existiam` em vez de criar outro (ADR-008).

### Alternativas Consideradas
- **PDF gerado no servidor (`reportlab`):** descartada para o prazo atual. Exigiria biblioteca de PDF, volume de arquivos no Docker, rota de download com `Content-Disposition` no Gateway e download por `fetch` com token na interface. O navegador já gera um PDF fiel ao que está na tela.
- **PDF enviado por e-mail no encerramento:** descartada porque a Notificação continua por HTTP e só escreve no log (ADR-004), sem anexos.
- **Certificado sem página, só com o código de validação:** descartada porque o participante precisa de um documento para imprimir e apresentar.

### Consequências
- **Positivas:** o `ms-certificados` fica sem dependências (não chama outros serviços e não guarda arquivos); a emissão em lote é rápida, porque só grava linhas no SQLite; o layout do certificado pode mudar sem reemitir nada, já que a página é montada a partir dos dados.
- **Negativas / Riscos:** o PDF depende do navegador e da impressora de quem imprime, então a aparência pode variar um pouco. O documento não tem assinatura digital: a prova de autenticidade é a validação pública pelo código. Como registrado no contrato (seção 8.1), qualquer `organizador` consegue chamar `POST /certificados/lote` direto, sem passar pelo encerramento; isso fica como risco aceito para o escopo do projeto.
