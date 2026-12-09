# Contratos compartilhados do EventHub

Este documento define os formatos que mais de um serviço usa (ou que a interface usa). Quem implementa os dois lados de uma integração segue exatamente o que está aqui. Qualquer mudança neste arquivo precisa ser combinada com quem consome o contrato antes de ir para o código.

A arquitetura está em `modificacoes Para Almenara.md`. Rotas usadas só pela tela do próprio serviço podem ficar só no Swagger dele.

---

## 1. Convenções gerais

| Item | Regra |
|:---- |:----- |
| Formato | JSON em UTF-8. |
| Nomes de campos | `snake_case`, em português, sem acento (`data_inicio`, `usuario_id`). |
| IDs | Inteiros. No JWT o `sub` é texto (exigência do PyJWT). |
| Datas e horários | ISO 8601: `"2027-10-20T14:00:00"`. Só data: `"2027-10-20"`. |
| Carga horária | Inteiro em minutos (`carga_horaria: 90`). A interface converte para horas. |
| Erros | Sempre `{"erro": "mensagem legível"}`, como já é feito hoje. |
| Listas | Array direto (`[...]`), sem envelope, como hoje. |
| Chamada entre serviços | Repassa o `Authorization` recebido, com `timeout=5`. Se o outro serviço não responder, devolve `503`. |

### Códigos de status

| Código | Quando usar |
|:------ |:----------- |
| `200` | Consulta ou alteração bem-sucedida. |
| `201` | Recurso criado. |
| `204` | Removido, sem corpo. |
| `400` | Corpo inválido, campo faltando ou estado que não permite a operação (atividade encerrada). |
| `401` | Token ausente, inválido ou expirado. |
| `403` | Token válido, mas sem permissão (papel errado ou não é o dono do evento). |
| `404` | Recurso não encontrado. |
| `409` | Duplicado (e-mail já cadastrado, já inscrito). |
| `422` | Regra de negócio não deixa (vagas esgotadas, palestrante sem cadastro). |
| `503` | Serviço do qual este depende está fora do ar. |

---

## 2. JWT e usuários

O JWT **não muda**. Payload:

```json
{"sub": "2", "nome": "André Organizador", "email": "andre@ifnmg.edu.br", "papel": "organizador", "exp": 1795120580}
```

`papel`: `admin`, `organizador` ou `participante`. Continua o `@requer_papel` do `comum/auth.py`.

**Regra do dono do evento:** onde este documento diz "dono do evento", o serviço confere `int(g.usuario["sub"]) == evento.organizador_id` da atividade (5.1). O `admin` não passa por essa regra.

### 2.1 Seed de demonstração

| ID | Nome | E-mail | Senha | Papel |
|:-- |:---- |:------ |:----- |:----- |
| 1 | Carlos Admin | `admin@ifnmg.edu.br` | `121345` | `admin` |
| 2 | André Organizador | `andre@ifnmg.edu.br` | `andrezinho` | `organizador` |
| 3 | Eric | `eric@ifnmg.edu.br` | `80028922` | `participante` |
| 4 | Ana Palestrante | `ana@exemplo.com` | `ana12345` | `participante` |
| 5 | Pâmella | `pamella@ifnmg.edu.br` | `pamella123` | `participante` |

- `ms-eventos`: evento 1 "Semana de SI" (aprovado, organizador 2), com a atividade 1 "Introdução a DevOps" (palestrante 4, 90 min, 40 vagas, aberta).
- `ms-inscricoes`: usuários 3 e 5 inscritos na atividade 1, sem presença.
- Os outros bancos começam vazios.

---

## 3. Identidade

### 3.1 `POST /auth/cadastro` (pública)

```json
{"nome": "Ana Palestrante", "email": "ana@exemplo.com", "senha": "ana12345"}
```

`201` com `{"id": 4, "nome": "...", "email": "...", "papel": "participante"}`. `400` se faltar campo ou a senha tiver menos de 6 caracteres. `409` se o e-mail já existe.

O papel é sempre `participante`. Organizadores são criados pelo admin com o `POST /usuarios` que já existe.

### 3.2 `GET /usuarios?email=` (`admin`, `organizador`)

Usada pelo `ms-eventos` para achar o palestrante. Devolve uma lista com zero ou um usuário, sem `senha_hash`:

```json
[{"id": 4, "nome": "Ana Palestrante", "email": "ana@exemplo.com", "papel": "participante"}]
```

Sem o parâmetro `email`, continua listando todos (só `admin`), como hoje.

---

## 4. Eventos

As rotas de evento que já existem (`POST /eventos`, `GET /eventos`, `GET /eventos/{id}`, `PUT /eventos/{id}`, `PATCH /eventos/{id}/aprovar`, `GET /eventos/relatorio`) **não mudam**. Entram duas rotas para as telas:

| Rota | Quem | Resposta |
|:---- |:---- |:-------- |
| `GET /eventos?status=pendente` | `admin` | Eventos com esse status (tela Aprovar eventos). Sem o parâmetro, continua listando os aprovados para todos. |
| `GET /eventos/meus` | `organizador` | Eventos com `organizador_id` igual ao do token, de qualquer status. |

---

## 5. Atividades (`ms-eventos`)

### 5.1 `GET /atividades/{id}` (autenticados)

Usada pelo Orquestrador, `ms-inscricoes`, `ms-materiais` e pela interface.

```json
{
  "id": 1,
  "evento_id": 1,
  "titulo": "Introdução a DevOps",
  "tipo": "palestra",
  "inicio": "2027-10-20T14:00:00",
  "fim": "2027-10-20T15:30:00",
  "carga_horaria": 90,
  "vagas": 40,
  "status": "aberta",
  "palestrante": {"id": 4, "nome": "Ana Palestrante", "email": "ana@exemplo.com"},
  "evento": {"titulo": "Semana de SI", "status": "aprovado", "local": "Auditório", "organizador_id": 2}
}
```

- `tipo`: `palestra`, `minicurso`, `gincana`, `roda_de_conversa`, `outro`.
- `status`: `aberta` ou `encerrada`.
- `vagas: null` significa sem limite.

### 5.2 `POST /eventos/{id}/atividades` (`organizador` dono do evento)

```json
{
  "titulo": "Introdução a DevOps",
  "tipo": "palestra",
  "inicio": "2027-10-20T14:00:00",
  "fim": "2027-10-20T15:30:00",
  "carga_horaria": 90,
  "vagas": 40,
  "palestrante_email": "ana@exemplo.com"
}
```

`201` com o objeto da 5.1. `403` se não é o dono. `422` se o e-mail do palestrante não tem cadastro (busca pela 3.2).

### 5.3 `GET /eventos/{id}/atividades` (autenticados)

Lista de objetos como o da 5.1, sem o campo `evento`.

### 5.4 `GET /atividades/minhas-palestras` (autenticados)

Atividades em que `palestrante_id` é o usuário do token. Mesmo formato da 5.3, com `evento_titulo`.

### 5.5 `PATCH /atividades/{id}/status` (`organizador` dono do evento)

Usada pelo Orquestrador no encerramento, com o token do organizador.

```json
{"status": "encerrada"}
```

`200` com a atividade. Repetir com o mesmo status não é erro.

---

## 6. Inscrição

### 6.1 `POST /inscricoes` no Orquestrador (`participante`)

```json
{"atividade_id": 1}
```

**201:**

```json
{"inscricao_id": 15, "atividade_id": 1, "evento_id": 1, "status": "ativa", "notificado": true}
```

Erros: `400` (evento não aprovado ou atividade encerrada), `404` (atividade não existe), `409` (já inscrito), `422` (vagas esgotadas), `503`.

### 6.2 `POST /inscricoes` no `ms-inscricoes` (`participante`)

Chamada pelo Orquestrador, que repassa o token do participante. O `usuario_id`, `nome` e `email` saem do token.

```json
{"atividade_id": 1, "evento_id": 1, "vagas": 40}
```

`201` com o objeto da 6.3. `409` se duplicada, `422` se não há vaga (conta as inscrições `ativa` da atividade).

### 6.3 Objeto inscrição

```json
{
  "id": 15,
  "atividade_id": 1,
  "evento_id": 1,
  "usuario_id": 3,
  "nome": "Eric",
  "email": "eric@ifnmg.edu.br",
  "status": "ativa",
  "presente": false,
  "data": "2027-10-01T10:12:00"
}
```

### 6.4 `GET /inscricoes?atividade_id=&presente=` (`organizador` dono do evento)

Lista de inscrições `ativa` da atividade. `presente=1` filtra só os presentes (usado no encerramento). Confere o dono pela 5.1.

### 6.5 `GET /inscricoes/minhas` (`participante`)

Lista de objetos da 6.3, cada um com `atividade_titulo`, `inicio` e `atividade_status`, que o `ms-inscricoes` busca pela 5.1. Se o `ms-eventos` estiver fora, esses três campos vêm `null`.

### 6.6 `PATCH /inscricoes/{id}/presenca` (`organizador` dono do evento)

Sem corpo. Marca `presente = 1`. `200` com o objeto da 6.3. `400` se a atividade já foi encerrada. Repetir não é erro.

### 6.7 `DELETE /inscricoes/{id}` (`participante`)

Já existe. Muda o status para `cancelada`. `400` se a atividade já foi encerrada.

---

## 7. Encerramento (Orquestrador)

### 7.1 `POST /encerramentos` (`organizador` dono do evento)

```json
{"atividade_id": 1}
```

Passos:

1. `GET /atividades/{id}` (5.1). Responde `403` se não é o dono.
2. `GET /inscricoes?atividade_id={id}&presente=1` (6.4).
3. `POST /certificados/lote` (8.1) com os presentes como `participante` e o palestrante como `palestrante`.
4. `PATCH /atividades/{id}/status` com `encerrada` (5.5).
5. `GET /materiais?atividade_id={id}` (9.2).
6. `POST /notificacoes` numa tentativa única, um aviso por pessoa (mensagens na seção 10):
   - certificado novo: o aviso leva o código;
   - participante presente: o aviso leva também os links do material, se houver.
7. Se todos os avisos com material chegaram, `DELETE /materiais?atividade_id={id}` (9.4).

**200:**

```json
{"atividade_id": 1, "emitidos": 2, "ja_existiam": 0, "notificados": 2, "materiais_enviados": 1, "materiais_pendentes": false}
```

- `notificados`: certificados novos cujo aviso chegou à Notificação.
- `materiais_enviados`: presentes que receberam os links do material.
- `materiais_pendentes`: `true` se o `ms-materiais` ou algum aviso falhou. O material não é apagado e é reenviado a todos os presentes no próximo encerramento.

Pode ser chamado de novo, por exemplo se algum serviço caiu no meio. A atividade já encerrada é aceita, e os certificados que já existem não são duplicados. Se o `ms-materiais` estiver fora, os certificados saem mesmo assim e o material fica pendente.

---

## 8. Certificados (`ms-certificados`)

### 8.1 `POST /certificados/lote` (`organizador`)

```json
{
  "atividade_id": 1,
  "atividade_titulo": "Introdução a DevOps",
  "evento_titulo": "Semana de SI",
  "data_atividade": "2027-10-20",
  "carga_horaria": 90,
  "pessoas": [
    {"usuario_id": 3, "nome": "Eric", "email": "eric@ifnmg.edu.br", "tipo": "participante"},
    {"usuario_id": 4, "nome": "Ana Palestrante", "email": "ana@exemplo.com", "tipo": "palestrante"}
  ]
}
```

**200:**

```json
{
  "emitidos": [{"codigo": "EH-7F3K9Q2A", "usuario_id": 3, "email": "eric@ifnmg.edu.br", "tipo": "participante"}],
  "ja_existiam": [{"codigo": "EH-2M8XW4PL", "usuario_id": 4, "email": "ana@exemplo.com", "tipo": "palestrante"}]
}
```

- `codigo`: `EH-` seguido de 8 letras maiúsculas e dígitos aleatórios (`secrets.choice`).
- Único em (`usuario_id`, `atividade_id`, `tipo`). Uma pessoa que já tem o certificado vai para `ja_existiam`.
- Limitação conhecida: qualquer `organizador` consegue chamar esta rota direto. Fica registrada como risco aceito para o escopo.

### 8.2 Objeto certificado

```json
{
  "codigo": "EH-7F3K9Q2A",
  "usuario_id": 3,
  "atividade_id": 1,
  "tipo": "participante",
  "nome": "Eric",
  "atividade_titulo": "Introdução a DevOps",
  "evento_titulo": "Semana de SI",
  "carga_horaria": 90,
  "data_atividade": "2027-10-20",
  "data_emissao": "2027-10-20T16:00:00"
}
```

### 8.3 Rotas de consulta

| Rota | Quem | Resposta |
|:---- |:---- |:-------- |
| `GET /certificados/meus` | autenticados | Lista de objetos da 8.2 do usuário do token. |
| `GET /certificados/{codigo}` | dono do certificado | Objeto da 8.2. `403` se for de outra pessoa. |
| `GET /certificados/validar/{codigo}` | Público | `{"valido": true, "nome", "tipo", "atividade_titulo", "evento_titulo", "carga_horaria", "data_atividade"}`, ou `404` com `{"valido": false}`. |

### 8.4 Texto do certificado (página da interface)

| Tipo | Texto |
|:---- |:----- |
| `participante` | Certificamos que **{nome}** participou da atividade "{atividade_titulo}", parte do evento {evento_titulo}, realizada em {data_atividade}, com carga horária de {horas}. |
| `palestrante` | Certificamos que **{nome}** ministrou a atividade "{atividade_titulo}", parte do evento {evento_titulo}, realizada em {data_atividade}, com carga horária de {horas}. |

Cabeçalho: "Instituto Federal do Norte de Minas Gerais, Campus Almenara". Rodapé: código do certificado, data de emissão e "Valide em {endereço da interface}/validar/{codigo}".

---

## 9. Materiais (`ms-materiais`)

O material é guardado só até o encerramento da atividade. No encerramento, o Orquestrador envia os links aos presentes junto com o aviso do certificado e depois apaga o material (7.1). O participante não consulta o material pela interface.

### 9.1 `POST /materiais` (palestrante da atividade)

```json
{"atividade_id": 1, "titulo": "Slides da palestra", "link": "https://drive.google.com/..."}
```

`201` com `{"id", "atividade_id", "titulo", "link", "enviado_por", "enviado_em"}`. `400` se faltar campo, o link não começar com `https://` ou a atividade já estiver encerrada. `403` se o usuário do token não é o `palestrante.id` da atividade (5.1).

### 9.2 `GET /materiais?atividade_id=` (palestrante ou organizador dono do evento)

Lista de objetos da 9.1. O palestrante usa na tela Minhas palestras; o Orquestrador usa no encerramento, com o token do organizador. Para outra pessoa responde `403`.

### 9.3 `DELETE /materiais/{id}` (quem enviou)

`204`. `403` se outra pessoa tentar apagar.

### 9.4 `DELETE /materiais?atividade_id=` (`organizador` dono do evento)

Apaga todo o material da atividade. Usada pelo Orquestrador no encerramento. `204`, também quando não havia material. `403` se não é o dono.

---

## 10. Notificação

`POST /notificacoes` **não muda**: `{"destinatario": "email", "mensagem": "texto"}`, escreve no log e responde `201`.

Mensagens usadas:

| Quando | Quem chama | Mensagem |
|:------ |:---------- |:-------- |
| Inscrição confirmada | Orquestrador | `Inscrição confirmada na atividade "{atividade_titulo}" ({inicio}).` |
| Certificado emitido | Orquestrador | `Seu certificado da atividade "{atividade_titulo}" está disponível. Código: {codigo}.` |
| Material da atividade (presentes) | Orquestrador | `Material da atividade "{atividade_titulo}": {titulo}: {link}; {titulo}: {link}.` |

No encerramento, o presente com certificado novo recebe as duas mensagens num aviso só, nessa ordem. Se a atividade não tem material, só a primeira.

---

## 11. API Gateway

| Prefixo | Método | Destino |
|:------- |:------ |:------- |
| `auth`, `usuarios` | todos | Identidade |
| `eventos`, `atividades` | todos | ms-eventos |
| `inscricoes` | `POST` | Orquestrador |
| `inscricoes` | os outros | ms-inscricoes |
| `encerramentos` | `POST` | Orquestrador |
| `certificados` | todos | ms-certificados |
| `materiais` | todos | ms-materiais |

Rotas públicas (sem token): `POST /auth/login`, `POST /auth/cadastro` e `GET /certificados/validar/*`.

O Nginx recebe `/api/...` e repassa ao Gateway sem o prefixo `/api`.
