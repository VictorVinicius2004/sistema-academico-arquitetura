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

## ADR-003: Banco por Serviço e Referência por ID

### Status
Aceito

### Contexto
Cada microsserviço de domínio do EventHub (`ms-eventos`, `ms-inscricoes`, `ms-certificados` e `ms-materiais`) precisa guardar seus próprios dados, mas várias telas e documentos mostram informações que pertencem a outro serviço. O certificado, por exemplo, exibe o nome do participante (Identidade), o título da atividade e o título do evento (`ms-eventos`). Era preciso decidir como esses dados seriam compartilhados sem acoplar os serviços pelo banco.

### Decisão
1. **Um banco SQLite por serviço:** nenhum serviço lê ou escreve no banco de outro. O acesso aos dados alheios é feito só pela API HTTP do dono.
2. **Referência por ID:** um serviço guarda apenas o ID do registro de outro serviço (por exemplo, `organizador_id` e `palestrante_id` no `ms-eventos`, `atividade_id` no `ms-inscricoes`), sem chave estrangeira entre bancos.
3. **Cópia no momento do registro:** dados que precisam aparecer depois são copiados quando o registro nasce. A atividade grava `palestrante_nome` e `palestrante_email` buscados na Identidade; a inscrição grava `nome` e `email` do token; o certificado grava `nome`, `atividade_titulo` e `evento_titulo` no encerramento.

### Alternativas Consideradas
- **Banco único compartilhado:** descartado por acoplar todos os serviços ao mesmo esquema; uma mudança de tabela quebraria serviços de outros integrantes e contraria o princípio de autonomia dos microsserviços.
- **Buscar os dados no dono a cada leitura:** descartado porque a página do certificado e a validação pública dependeriam de três serviços no ar ao mesmo tempo, além de multiplicar chamadas de rede.

### Consequências
- **Positivas:** cada serviço evolui o próprio esquema sozinho; a validação pública do certificado e a consulta de uma atividade funcionam sem chamar outros serviços; os bancos podem ser apagados e recriados por serviço (`docker compose down -v`).
- **Negativas / Riscos:** os dados copiados podem ficar desatualizados — se o palestrante mudar o nome na Identidade, a atividade e os certificados já emitidos continuam com o nome antigo. Também não há integridade referencial entre bancos: um `atividade_id` pode apontar para uma atividade que não existe mais, e quem consulta precisa tratar o `404`.

---

## ADR-004: Notificação Síncrona e Tolerante a Falha

### Status
Aceito

### Contexto
A inscrição e o encerramento da atividade precisam avisar as pessoas: a confirmação da inscrição, o código do certificado e o link do material. O aviso é importante para o usuário, mas não faz parte da regra de negócio: uma inscrição gravada continua válida mesmo que o e-mail não saia. Era preciso decidir como o Orquestrador chama o Serviço de Notificação e o que fazer quando ele está fora do ar.

### Decisão
1. **Chamada HTTP síncrona:** o Orquestrador chama `POST /notificacoes` com `timeout=5`, repassando o token de quem iniciou o fluxo.
2. **Depois de gravar:** o aviso só é enviado depois que a inscrição foi criada ou que os certificados foram emitidos e a atividade foi encerrada.
3. **Tentativa única e sem desfazer nada:** se a Notificação não responder, o fluxo segue. A resposta informa o que aconteceu: `notificado: false` na inscrição; `notificados` e `materiais_pendentes` no encerramento.
4. **E-mail simulado:** a Notificação escreve a mensagem no log (`docker compose logs notificacao`), sem servidor SMTP.

### Alternativas Consideradas
- **Fila de mensagens (RabbitMQ):** descartada porque seria mais um serviço para configurar e operar num projeto de uma semana. A fila garantiria a entrega com novas tentativas, mas nenhum fluxo do EventHub precisa dessa garantia.
- **Desfazer a operação quando a Notificação falha:** descartada porque um serviço de apoio fora do ar impediria o participante de se inscrever.

### Consequências
- **Positivas:** a falha da Notificação não derruba a inscrição nem o encerramento, o que se demonstra com `docker compose stop notificacao`. O fluxo é fácil de seguir e de explicar, sem componentes extras.
- **Negativas / Riscos:** um aviso perdido não é reenviado automaticamente. A exceção é o material: se algum aviso com os links falhar, ele não é apagado e volta a ser enviado no próximo encerramento (ADR-009). Como a chamada é síncrona, uma Notificação lenta atrasa a resposta em até 5 segundos.

---

## ADR-005: Escopo Reduzido e sem Integração com o Pharus

### Status
Aceito

### Contexto
A nova versão do EventHub para o Campus Almenara precisava ficar pronta em cerca de uma semana, com cinco integrantes, e agora com interface web. A entrevista com a professora Suzane mostrou que o campus usa o Pharus, o sistema da instituição, para as inscrições. Integrar com ele exigiria acesso a uma API externa que o grupo não controla.

### Decisão
1. **Sem integração com o Pharus:** o EventHub funciona sozinho, com cadastro, eventos, inscrições, presença, certificados e materiais próprios.
2. **Foco no fluxo completo com interface:** a prioridade é o caminho do cadastro do organizador até o certificado e o envio do material, funcionando de ponta a ponta no navegador.
3. **Fora do escopo:** envio real de e-mail (a Notificação escreve no log), PDF gerado no servidor (ADR-011), upload de arquivos (ADR-009), fila de mensagens (ADR-004) e vários palestrantes por atividade (ADR-006).

### Alternativas Consideradas
- **Integrar com o Pharus:** descartada pelo prazo e pela falta de acesso à API dele. Fica como melhoria futura.
- **Implementar toda a arquitetura planejada:** descartada porque o grupo entregaria várias partes pela metade, sem nenhum fluxo funcionando por completo.

### Consequências
- **Positivas:** o sistema pode ser demonstrado inteiro com `docker compose up --build`, sem depender de serviços externos. Cada integrante teve uma parte possível de terminar no prazo.
- **Negativas / Riscos:** no campus, as pessoas teriam inscrições em dois sistemas até haver uma integração. Os itens deixados de fora precisam ser feitos antes de um uso real, principalmente o envio de e-mail.

---

## ADR-006: Atividade como Unidade de Inscrição, Presença e Certificado

### Status
Aceito

### Contexto
Na primeira versão, a inscrição, a presença e o certificado eram ligados ao evento inteiro. A entrevista com a professora Suzane mostrou que, no Campus Almenara, um mesmo evento mistura formatos (palestra, minicurso, gincana, roda de conversa), cada um com horário, palestrante e carga horária próprios, e que no Pharus o participante se inscreve em cada atividade separadamente.

### Decisão
1. **O evento agrupa atividades:** o `ms-eventos` ganha a tabela `atividades`, com `evento_id`, `tipo` (`palestra`, `minicurso`, `gincana`, `roda_de_conversa`, `outro`), `inicio`, `fim`, `carga_horaria` em minutos, `vagas` (nulo = sem limite), o palestrante e o `status` (`aberta` ou `encerrada`).
2. **A atividade é a unidade do ciclo:** a inscrição (`ms-inscricoes`), a presença (campo `presente` da inscrição) e o certificado (`ms-certificados`) passam a referenciar `atividade_id`. O `evento_id` fica na inscrição só para consultas.
3. **Um palestrante por atividade:** o organizador informa o e-mail; o `ms-eventos` busca o usuário na Identidade (`GET /usuarios?email=`) e recusa com `422` se não houver cadastro. Palestrante não é papel do JWT, é o usuário gravado em `palestrante_id`.
4. **Só o dono do evento** (`organizador_id` igual ao `sub` do token) cria atividades e encerra a atividade (`PATCH /atividades/{id}/status`).
5. **Contrato único da atividade:** `GET /atividades/{id}` devolve a atividade com o palestrante e os dados do evento (`titulo`, `status`, `local`, `organizador_id`), usado pelo Orquestrador, `ms-inscricoes` e `ms-materiais` para conferir permissões e status.

### Alternativas Consideradas
- **Manter a inscrição por evento:** descartado porque não representa eventos com várias atividades e não permite carga horária e certificado por atividade.
- **Atividade como microsserviço separado:** descartado porque atividade e evento mudam juntos e compartilham a regra do dono; separar exigiria mais uma chamada de rede em todas as verificações.
- **Vários palestrantes por atividade:** descartado pelo prazo; exigiria uma tabela extra e mudaria o formato do contrato usado por três serviços.

### Consequências
- **Positivas:** o modelo corresponde ao que o campus faz hoje; o certificado sai com a carga horária real de cada atividade; as regras de vagas e encerramento ficam por atividade.
- **Negativas / Riscos:** `GET /atividades/{id}` vira dependência de quase todos os fluxos — se o `ms-eventos` cair, inscrição, presença, encerramento e materiais param (respondem `503`). Não há certificado do evento inteiro, que fica como melhoria futura.

---

## ADR-007: Presença como Campo da Inscrição, Marcada por Lista de Chamada

### Status
Aceito

### Contexto
O certificado só deve ser emitido para quem compareceu à atividade, então o sistema precisa registrar a presença de cada inscrito. Era preciso decidir onde guardar essa informação, quem a registra e de que forma, considerando que o Orquestrador precisa obter a lista de presentes no encerramento e que, no Campus Almenara, a chamada costuma ser feita pelo próprio organizador durante a atividade.

### Decisão
1. **Campo na inscrição:** a presença é a coluna `presente` (0 ou 1) da tabela `inscricoes` do `ms-inscricoes`, ao lado de `status`. Como a inscrição é única por `(atividade_id, usuario_id)`, cada pessoa tem no máximo uma presença por atividade.
2. **Lista de chamada:** o organizador dono do evento abre a tela Lista de chamada, que lista as inscrições `ativa` da atividade (`GET /inscricoes?atividade_id=`), e marca cada presente com `PATCH /inscricoes/{id}/presenca`. A operação é idempotente: marcar de novo não é erro.
3. **Regras de permissão e estado:** o `ms-inscricoes` confere o dono do evento consultando a atividade no `ms-eventos` (contrato 5.1) e recusa com `400` a marcação de presença e o cancelamento depois que a atividade foi encerrada.
4. **Uso no encerramento:** o Orquestrador busca só os presentes com `GET /inscricoes?atividade_id=&presente=1` e emite os certificados para eles.

### Alternativas Consideradas
- **Tabela ou microsserviço de presença separado:** descartado porque a presença não existe sem a inscrição; separar exigiria mais uma chamada entre serviços e manter dois registros consistentes para o mesmo par pessoa/atividade.
- **Check-in feito pelo participante (QR Code ou código da atividade):** descartado por exigir geração e validação de códigos, celular com câmera e conexão na sala, e por permitir que alguém repasse o código a quem não compareceu.
- **Presença registrada no evento inteiro:** descartado pela ADR-006, já que a carga horária e o certificado são por atividade.

### Consequências
- **Positivas:** o modelo é simples (uma coluna e uma rota); a lista de presentes sai de uma única consulta ao próprio banco; marcar presença de novo não causa erro, o que tolera clique duplo e nova tentativa após falha de rede.
- **Negativas / Riscos:** a presença depende da atenção do organizador, sem prova de que a pessoa esteve na sala; não há como desmarcar uma presença lançada por engano pela interface; e, como a regra do dono consulta o `ms-eventos`, a lista de chamada fica indisponível (`503`) quando esse serviço está fora do ar.

---

## ADR-008: Encerramento Repetível no Lugar de Saga

### Status
Aceito

### Contexto
O encerramento da atividade (`POST /encerramentos` no Orquestrador) passa por quatro serviços: busca a atividade e os presentes, emite os certificados em lote, marca a atividade como encerrada, envia os avisos e o material. Se um serviço cair no meio, parte dos passos já foi feita em outros bancos. Era preciso decidir como manter os dados consistentes sem uma transação entre serviços.

### Decisão
O encerramento pode ser **chamado de novo quantas vezes for preciso**, e cada passo aceita ser repetido sem efeito duplicado.

1. **Ordem dos passos:** primeiro o que não pode faltar (certificados), depois a mudança de status da atividade e, por último, o que pode falhar sem prejuízo (avisos e material).
2. **Certificados sem duplicar:** o `ms-certificados` tem `UNIQUE (usuario_id, atividade_id, tipo)`. Na repetição, quem já tinha certificado volta em `ja_existiam`, e só quem é novo recebe o aviso com o código.
3. **Status repetível:** o `PATCH /atividades/{id}/status` com `encerrada` numa atividade já encerrada não é erro.
4. **`503` com "tente de novo":** se um serviço dos passos 1 a 4 não responder, o Orquestrador devolve `503` com a mensagem "Tente encerrar de novo", e o organizador clica de novo.

### Alternativas Consideradas
- **Saga com compensação:** cada passo teria uma ação para desfazer (apagar certificados, reabrir a atividade). Descartada porque exigiria rotas de compensação em vários serviços e um registro do andamento da saga, e desfazer um certificado já emitido não faz sentido para o usuário.
- **Transação distribuída (two-phase commit):** descartada porque cada serviço tem o próprio SQLite (ADR-003), e o protocolo seria complexo demais para o escopo.

### Consequências
- **Positivas:** não há código de compensação. Uma falha no meio é resolvida repetindo a mesma chamada, e o resultado final é o mesmo de uma execução sem falha.
- **Negativas / Riscos:** entre a falha e a nova tentativa, os dados ficam parcialmente atualizados (por exemplo, certificados emitidos com a atividade ainda aberta). A consistência depende de o organizador repetir o encerramento, porque nada repete sozinho.

---

## ADR-009: Material como Link Temporário, Enviado aos Presentes no Encerramento

### Status
Aceito

### Contexto
O palestrante precisa entregar o material da atividade (slides, artigos, código) a quem participou. Era preciso decidir onde guardar o material, em que formato e como ele chega aos participantes.

### Decisão
1. **Microsserviço próprio:** o `ms-materiais` (porta `5007`, banco `materiais.db`) guarda o material. Ele consulta a atividade no `ms-eventos` para saber quem é o palestrante e o organizador dono do evento.
2. **Link, não arquivo:** o material é um título e um link que começa com `https://` (Google Drive, GitHub, etc.). Só o palestrante cadastra ou apaga, pela tela Minhas palestras.
3. **Guardado só até o encerramento:** no `POST /encerramentos`, o Orquestrador busca os links e os envia na mensagem de cada participante presente. Quando todos os avisos chegam, ele chama `DELETE /materiais?atividade_id=` e o material é apagado.
4. **Acesso restrito antes do encerramento:** `GET /materiais` só responde ao palestrante e ao organizador dono do evento. O participante recebe o material pela mensagem, não pela interface. Depois do encerramento, não é possível cadastrar novos materiais.
5. **Material pendente:** se o `ms-materiais` estiver fora ou algum aviso falhar, os certificados saem mesmo assim, o material não é apagado e a resposta traz `materiais_pendentes: true`. Um novo encerramento envia os links de novo a todos os presentes.

### Alternativas Consideradas
- **Upload de arquivo:** descartada porque exigiria volume de arquivos, limite de tamanho, download com token pelo Gateway e verificação do conteúdo enviado.
- **Guardar o material no `ms-eventos`:** descartada porque misturaria duas responsabilidades e aumentaria o serviço do qual quase todos os fluxos já dependem (ADR-006).
- **Material sempre disponível na página do certificado:** descartada porque obrigaria o EventHub a guardar e controlar o acesso ao material para sempre. O envio no encerramento entrega o material uma vez e libera o armazenamento.

### Consequências
- **Positivas:** o `ms-materiais` fica pequeno e sem arquivos. Só quem esteve presente recebe o material, e o armazenamento é liberado ao fim de cada atividade.
- **Negativas / Riscos:** o EventHub não controla o link: se o palestrante apagar o arquivo no Drive, o link enviado deixa de funcionar. Quem perder a mensagem não consegue pegar o material de novo pelo sistema. Como a Notificação só escreve no log (ADR-004), na demonstração o "e-mail" com o material aparece em `docker compose logs notificacao`.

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
