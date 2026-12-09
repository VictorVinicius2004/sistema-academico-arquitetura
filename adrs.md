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

## ADR-010: Interface Web SPA em React com Proxy Reverso em Mesma Origem (`/api`)

### Status
Aceito

### Contexto
O EventHub expõe suas funcionalidades por meio de um API Gateway na porta `5000`, responsável por validar tokens JWT e rotear requisições para os serviços internos. Para atender aos diferentes perfis de acesso (`admin`, `organizador`, `participante` e visitantes públicos na validação de certificados) e permitir o desenvolvimento paralelo da equipe em uma única interface web, era necessário definir a arquitetura do front-end e a estratégia de comunicação com o Gateway sem introduzir bloqueios de CORS (*Cross-Origin Resource Sharing*) nos microsserviços.

### Decisão
Construir a interface web como uma **SPA (Single Page Application)** na pasta `web/` utilizando **React**, **Vite** e **React Router (`react-router-dom`)**, estilizada com **Pico.css**, adotando proxy reverso sob o prefixo `/api` para manter todas as chamadas na mesma origem:

1. **Roteamento e Controle de Acesso no Cliente:** o `App.jsx` centraliza as rotas da aplicação e utiliza o componente `Protegida` para restringir telas por perfil (`papel`) lido do payload do JWT armazenado em `localStorage`, complementando a segurança aplicada no servidor.
2. **Cliente HTTP Único (`api.js`):** todas as requisições partem de uma função centralizada que injeta automaticamente o cabeçalho `Authorization: Bearer <token>`, trata respostas `401` encerrando a sessão e prefixa os caminhos com `/api`.
3. **Proxy em Mesma Origem:**
   - **Em desenvolvimento:** o servidor do Vite (`vite.config.js`, porta `5173`) intercepta chamadas para `/api/*`, remove o prefixo `/api` e encaminha ao API Gateway (`http://localhost:5000`).
   - **Em produção (Docker Compose):** um contêiner **Nginx** (`web`, porta `3000`) serve os arquivos estáticos compilados (`dist/`) e atua como proxy reverso de `/api/` para `http://gateway:5000/`.

### Alternativas Consideradas
- **Páginas HTML/JavaScript estáticas separadas sem bundler:** descartada por exigir duplicação da barra de navegação e da lógica de verificação de sessão em múltiplos arquivos HTML, além de dificultar o trabalho simultâneo dos integrantes da equipe.
- **Chamadas diretas do navegador para `http://localhost:5000` com headers CORS no back-end:** descartada por acoplar regras de origem HTTP ao API Gateway e aos microsserviços Python e por exigir URLs fixas diferentes entre o ambiente local e o Docker.
- **Templates server-side (Jinja2) renderizados pelo Flask:** descartada por misturar responsabilidade de apresentação ao API Gateway, quebrando o princípio de mantê-lo leve e focado apenas em roteamento e autenticação.

### Consequências
- **Positivas:** Elimina completamente erros de CORS sem alterar o código do back-end; permite navegação fluida sem recarregamento de página; isola cada tela em componentes `.jsx` independentes para desenvolvimento paralelo; entrega um artefato final leve servido pelo Nginx no Docker Compose.
- **Negativas / Riscos:** Exige etapa de build (`npm run build` / Node.js) durante a construção da imagem Docker; como a proteção de rotas no React (`Protegida.jsx`) atua apenas na experiência de navegação, a segurança real permanece dependente da validação do token e do `@requer_papel` no back-end.