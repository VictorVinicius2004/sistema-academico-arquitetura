import os
import sys
from pathlib import Path

import requests
from flask import Flask, request, jsonify, g
from flasgger import Swagger

# Localiza a raiz do projeto
RAIZ_PROJETO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ_PROJETO))

from database import conectar, criar_tabela  # noqa: E402
from comum.auth import requer_papel  # noqa: E402


app = Flask(__name__)
app.config["SWAGGER"] = {"title": "EventHub - ms-eventos", "uiversion": 3}
Swagger(app)

URL_IDENTIDADE = os.getenv("URL_IDENTIDADE", "http://localhost:5001")

TIPOS_ATIVIDADE = ("palestra", "minicurso", "gincana", "roda_de_conversa", "outro")

# Garante que as tabelas de eventos e atividades existam
criar_tabela()


def usuario_id_do_token():
    """Devolve o sub do token como int, ou None se for inválido."""
    try:
        return int(g.usuario["sub"])
    except (KeyError, ValueError, TypeError):
        return None


def montar_atividade(a, evento=None):
    """Monta a atividade no formato do contrato 5.1."""
    dados = {
        "id": a["id"],
        "evento_id": a["evento_id"],
        "titulo": a["titulo"],
        "tipo": a["tipo"],
        "inicio": a["inicio"],
        "fim": a["fim"],
        "carga_horaria": a["carga_horaria"],
        "vagas": a["vagas"],
        "status": a["status"],
        "palestrante": {
            "id": a["palestrante_id"],
            "nome": a["palestrante_nome"],
            "email": a["palestrante_email"],
        },
    }
    if evento is not None:
        dados["evento"] = {
            "titulo": evento["titulo"],
            "status": evento["status"],
            "local": evento["local"],
            "organizador_id": evento["organizador_id"],
        }
    return dados


@app.route("/", methods=["GET"])
def inicio():
    """Verifica se o serviço está no ar.
    ---
    tags: [Saúde]
    responses:
      200:
        description: Serviço funcionando
    """
    return jsonify({
        "mensagem": "Microsserviço de Eventos funcionando!"
    }), 200


# CADASTRAR EVENTO
@app.route("/eventos", methods=["POST"])
@requer_papel("organizador")
def cadastrar_evento():
    """Organizador propõe um evento (nasce pendente).
    ---
    tags: [Eventos]
    security: [{Bearer: []}]
    parameters:
      - in: body
        name: body
        required: true
        schema:
          type: object
          required: [titulo, descricao, data, local]
          properties:
            titulo: {type: string, example: "SNCT 2027"}
            descricao: {type: string, example: "Semana Nacional de Ciência e Tecnologia"}
            data: {type: string, example: "2027-10-20"}
            local: {type: string, example: "IFNMG - Campus Almenara"}
    responses:
      201:
        description: Evento cadastrado com status pendente
      400:
        description: Campo obrigatório ausente
      403:
        description: Papel sem permissão
    """
    dados = request.get_json(silent=True)

    if not isinstance(dados, dict):
        return jsonify({"erro": "Envie os dados do evento em formato JSON"}), 400

    campos_obrigatorios = [
        "titulo",
        "descricao",
        "data",
        "local"
    ]

    for campo in campos_obrigatorios:
        if not dados.get(campo):
            return jsonify({
                "erro": f"O campo {campo} é obrigatório"
            }), 400

    # O ID do organizador vem do token JWT
    organizador_id = usuario_id_do_token()
    if organizador_id is None:
        return jsonify({"erro": "Identificação do organizador inválida"}), 401

    conexao = conectar()

    cursor = conexao.execute("""
        INSERT INTO eventos
        (titulo, descricao, data, local, organizador_id)
        VALUES (?, ?, ?, ?, ?)
    """, (
        dados["titulo"],
        dados["descricao"],
        dados["data"],
        dados["local"],
        organizador_id
    ))

    conexao.commit()
    evento_id = cursor.lastrowid
    conexao.close()

    return jsonify({
        "mensagem": "Evento cadastrado com sucesso!",
        "id": evento_id,
        "status": "pendente"
    }), 201


# LISTAR EVENTOS (aprovados, ou filtrados por status para o admin)
@app.route("/eventos", methods=["GET"])
@requer_papel()
def listar_eventos():
    """Lista os eventos aprovados. O admin pode filtrar por status.
    ---
    tags: [Eventos]
    security: [{Bearer: []}]
    parameters:
      - in: query
        name: status
        type: string
        enum: [pendente, aprovado, rejeitado]
        required: false
        description: Só vale para o admin. Sem o parâmetro, lista os aprovados.
    responses:
      200:
        description: Lista de eventos
    """
    status = (request.args.get("status") or "").strip()
    if not status or g.usuario.get("papel") != "admin":
        status = "aprovado"

    conexao = conectar()

    eventos = conexao.execute("""
        SELECT * FROM eventos
        WHERE status = ?
        ORDER BY data
    """, (status,)).fetchall()

    conexao.close()

    lista_eventos = [dict(evento) for evento in eventos]

    return jsonify(lista_eventos), 200


# MEUS EVENTOS (organizador)
@app.route("/eventos/meus", methods=["GET"])
@requer_papel("organizador")
def meus_eventos():
    """Eventos do organizador logado, de qualquer status.
    ---
    tags: [Eventos]
    security: [{Bearer: []}]
    responses:
      200:
        description: Lista de eventos do organizador
      403:
        description: Papel sem permissão
    """
    organizador_id = usuario_id_do_token()
    if organizador_id is None:
        return jsonify({"erro": "Identificação do organizador inválida"}), 401

    conexao = conectar()
    eventos = conexao.execute(
        "SELECT * FROM eventos WHERE organizador_id = ? ORDER BY data",
        (organizador_id,)
    ).fetchall()
    conexao.close()

    return jsonify([dict(e) for e in eventos]), 200


# BUSCAR EVENTO POR ID
@app.route("/eventos/<int:id>", methods=["GET"])
@requer_papel()
def buscar_evento(id):
    """Busca um evento pelo ID.
    ---
    tags: [Eventos]
    security: [{Bearer: []}]
    parameters:
      - in: path
        name: id
        type: integer
        required: true
    responses:
      200:
        description: Evento encontrado
      404:
        description: Evento não encontrado
    """
    conexao = conectar()

    evento = conexao.execute(
        "SELECT * FROM eventos WHERE id = ?",
        (id,)
    ).fetchone()

    conexao.close()

    if evento is None:
        return jsonify({
            "erro": "evento não encontrado"
        }), 404

    return jsonify(dict(evento)), 200


# EDITAR EVENTO
@app.route("/eventos/<int:id>", methods=["PUT"])
@requer_papel("organizador")
def editar_evento(id):
    """Edita um evento do próprio organizador.
    ---
    tags: [Eventos]
    security: [{Bearer: []}]
    parameters:
      - in: path
        name: id
        type: integer
        required: true
      - in: body
        name: body
        required: true
        schema:
          type: object
          required: [titulo, descricao, data, local]
          properties:
            titulo: {type: string}
            descricao: {type: string}
            data: {type: string}
            local: {type: string}
    responses:
      200:
        description: Evento atualizado
      403:
        description: Evento de outro organizador
      404:
        description: Evento não encontrado
    """
    dados = request.get_json(silent=True)

    if not isinstance(dados, dict):
        return jsonify({"erro": "Envie os dados para edição em formato JSON"}), 400

    campos_obrigatorios = [
        "titulo",
        "descricao",
        "data",
        "local"
    ]

    for campo in campos_obrigatorios:
        if not dados.get(campo):
            return jsonify({
                "erro": f"O campo {campo} é obrigatório"
            }), 400

    organizador_id = usuario_id_do_token()
    if organizador_id is None:
        return jsonify({"erro": "Identificação do organizador inválida"}), 401

    conexao = conectar()

    evento = conexao.execute(
        "SELECT * FROM eventos WHERE id = ?",
        (id,)
    ).fetchone()

    if evento is None:
        conexao.close()
        return jsonify({"erro": "evento não encontrado"}), 404

    # Verifica se o evento pertence ao organizador autenticado
    if evento["organizador_id"] != organizador_id:
        conexao.close()
        return jsonify({"erro": "Você não pode editar eventos de outro organizador"}), 403

    conexao.execute("""
        UPDATE eventos
        SET titulo = ?, descricao = ?, data = ?, local = ?
        WHERE id = ?
    """, (
        dados["titulo"],
        dados["descricao"],
        dados["data"],
        dados["local"],
        id
    ))

    conexao.commit()
    conexao.close()

    return jsonify({
        "mensagem": "Evento atualizado com sucesso!"
    }), 200


# APROVAR EVENTO
@app.route("/eventos/<int:id>/aprovar", methods=["PATCH"])
@requer_papel("admin")
def aprovar_evento(id):
    """Admin aprova um evento pendente.
    ---
    tags: [Eventos]
    security: [{Bearer: []}]
    parameters:
      - in: path
        name: id
        type: integer
        required: true
    responses:
      200:
        description: Evento aprovado
      404:
        description: Evento não encontrado
    """
    conexao = conectar()

    evento = conexao.execute(
        "SELECT * FROM eventos WHERE id = ?",
        (id,)
    ).fetchone()

    if evento is None:
        conexao.close()
        return jsonify({"erro": "evento não encontrado"}), 404

    conexao.execute(
        "UPDATE eventos SET status = 'aprovado' WHERE id = ?",
        (id,)
    )

    conexao.commit()
    conexao.close()

    return jsonify({
        "mensagem": "Evento aprovado com sucesso!"
    }), 200


# RELATÓRIO DE EVENTOS
@app.route("/eventos/relatorio", methods=["GET"])
@requer_papel("admin")
def relatorio_eventos():
    """Quantidade de eventos por status.
    ---
    tags: [Eventos]
    security: [{Bearer: []}]
    responses:
      200:
        description: Contagem por status
    """
    conexao = conectar()

    resultados = conexao.execute("""
        SELECT status, COUNT(*) AS quantidade
        FROM eventos
        GROUP BY status
    """).fetchall()

    conexao.close()

    relatorio = {
        "pendente": 0,
        "aprovado": 0,
        "rejeitado": 0
    }

    for resultado in resultados:
        relatorio[resultado["status"]] = resultado["quantidade"]

    return jsonify(relatorio), 200


# CRIAR ATIVIDADE NO EVENTO (contrato 5.2)
@app.route("/eventos/<int:id>/atividades", methods=["POST"])
@requer_papel("organizador")
def criar_atividade(id):
    """Organizador dono do evento cria uma atividade com palestrante.
    ---
    tags: [Atividades]
    security: [{Bearer: []}]
    parameters:
      - in: path
        name: id
        type: integer
        required: true
        description: ID do evento
      - in: body
        name: body
        required: true
        schema:
          type: object
          required: [titulo, tipo, inicio, fim, carga_horaria, palestrante_email]
          properties:
            titulo: {type: string, example: "Git na prática"}
            tipo:
              type: string
              enum: [palestra, minicurso, gincana, roda_de_conversa, outro]
            inicio: {type: string, example: "2027-10-21T09:00:00"}
            fim: {type: string, example: "2027-10-21T11:00:00"}
            carga_horaria: {type: integer, description: "Em minutos", example: 120}
            vagas: {type: integer, description: "Nulo = sem limite", example: 20}
            palestrante_email: {type: string, example: "ana@exemplo.com"}
    responses:
      201:
        description: Atividade criada (formato do contrato 5.1, com evento)
      400:
        description: Campo obrigatório ausente ou inválido
      403:
        description: Quem chama não é o dono do evento
      404:
        description: Evento não encontrado
      422:
        description: Palestrante precisa ter cadastro no sistema
      503:
        description: Serviço de Identidade indisponível
    """
    organizador_id = usuario_id_do_token()
    if organizador_id is None:
        return jsonify({"erro": "Identificação do organizador inválida"}), 401

    conexao = conectar()
    evento = conexao.execute("SELECT * FROM eventos WHERE id = ?", (id,)).fetchone()
    conexao.close()

    if evento is None:
        return jsonify({"erro": "evento não encontrado"}), 404
    if evento["organizador_id"] != organizador_id:
        return jsonify({"erro": "só o organizador do evento pode criar atividades"}), 403

    dados = request.get_json(silent=True)
    if not isinstance(dados, dict):
        return jsonify({"erro": "Envie os dados da atividade em formato JSON"}), 400

    for campo in ("titulo", "tipo", "inicio", "fim", "carga_horaria", "palestrante_email"):
        if dados.get(campo) in (None, ""):
            return jsonify({"erro": f"O campo {campo} é obrigatório"}), 400

    if dados["tipo"] not in TIPOS_ATIVIDADE:
        return jsonify({"erro": f"tipo deve ser um destes: {', '.join(TIPOS_ATIVIDADE)}"}), 400

    carga_horaria = dados["carga_horaria"]
    if not isinstance(carga_horaria, int) or isinstance(carga_horaria, bool) or carga_horaria <= 0:
        return jsonify({"erro": "carga_horaria deve ser um número inteiro de minutos maior que zero"}), 400

    vagas = dados.get("vagas")
    if vagas is not None and (not isinstance(vagas, int) or isinstance(vagas, bool) or vagas <= 0):
        return jsonify({"erro": "vagas deve ser um número inteiro maior que zero, ou nulo"}), 400

    if str(dados["fim"]) <= str(dados["inicio"]):
        return jsonify({"erro": "fim deve ser depois de inicio"}), 400

    palestrante_email = str(dados["palestrante_email"]).strip().lower()

    # Busca o palestrante no Serviço de Identidade, repassando o token
    try:
        r = requests.get(
            f"{URL_IDENTIDADE}/usuarios",
            params={"email": palestrante_email},
            headers={"Authorization": request.headers.get("Authorization", "")},
            timeout=5,
        )
        encontrados = r.json() if r.status_code == 200 else None
    except (requests.RequestException, ValueError):
        return jsonify({"erro": "serviço de identidade indisponível"}), 503

    if not encontrados:
        return jsonify({"erro": "palestrante precisa ter cadastro no sistema"}), 422

    palestrante = encontrados[0]

    conexao = conectar()
    cursor = conexao.execute("""
        INSERT INTO atividades
        (evento_id, titulo, tipo, inicio, fim, carga_horaria, vagas,
         palestrante_id, palestrante_nome, palestrante_email)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        id,
        dados["titulo"],
        dados["tipo"],
        dados["inicio"],
        dados["fim"],
        carga_horaria,
        vagas,
        palestrante["id"],
        palestrante["nome"],
        palestrante["email"],
    ))
    conexao.commit()
    nova = conexao.execute("SELECT * FROM atividades WHERE id = ?", (cursor.lastrowid,)).fetchone()
    conexao.close()

    return jsonify(montar_atividade(nova, evento)), 201


# LISTAR ATIVIDADES DO EVENTO
@app.route("/eventos/<int:id>/atividades", methods=["GET"])
@requer_papel()
def listar_atividades(id):
    """Lista as atividades de um evento.
    ---
    tags: [Atividades]
    security: [{Bearer: []}]
    parameters:
      - in: path
        name: id
        type: integer
        required: true
        description: ID do evento
    responses:
      200:
        description: Lista de atividades (formato do contrato 5.1, sem evento)
      404:
        description: Evento não encontrado
    """
    conexao = conectar()
    evento = conexao.execute("SELECT id FROM eventos WHERE id = ?", (id,)).fetchone()
    if evento is None:
        conexao.close()
        return jsonify({"erro": "evento não encontrado"}), 404

    atividades = conexao.execute(
        "SELECT * FROM atividades WHERE evento_id = ? ORDER BY inicio",
        (id,)
    ).fetchall()
    conexao.close()

    return jsonify([montar_atividade(a) for a in atividades]), 200


# MINHAS PALESTRAS (atividades em que o usuário é palestrante)
@app.route("/atividades/minhas-palestras", methods=["GET"])
@requer_papel()
def minhas_palestras():
    """Atividades em que o usuário logado é o palestrante.
    ---
    tags: [Atividades]
    security: [{Bearer: []}]
    responses:
      200:
        description: Lista de atividades, cada uma com evento_titulo
    """
    usuario_id = usuario_id_do_token()
    if usuario_id is None:
        return jsonify({"erro": "Identificação do usuário inválida"}), 401

    conexao = conectar()
    linhas = conexao.execute("""
        SELECT a.*, e.titulo AS evento_titulo
        FROM atividades a
        JOIN eventos e ON e.id = a.evento_id
        WHERE a.palestrante_id = ?
        ORDER BY a.inicio
    """, (usuario_id,)).fetchall()
    conexao.close()

    resultado = []
    for linha in linhas:
        item = montar_atividade(linha)
        item["evento_titulo"] = linha["evento_titulo"]
        resultado.append(item)

    return jsonify(resultado), 200


# BUSCAR ATIVIDADE (contrato 5.1)
@app.route("/atividades/<int:id>", methods=["GET"])
@requer_papel()
def buscar_atividade(id):
    """Busca uma atividade com os dados do evento (usado pelos outros serviços).
    ---
    tags: [Atividades]
    security: [{Bearer: []}]
    parameters:
      - in: path
        name: id
        type: integer
        required: true
    responses:
      200:
        description: Atividade no formato do contrato 5.1
        examples:
          application/json:
            id: 1
            evento_id: 1
            titulo: "Introdução a DevOps"
            tipo: palestra
            inicio: "2027-10-20T19:00:00"
            fim: "2027-10-20T20:30:00"
            carga_horaria: 90
            vagas: 40
            status: aberta
            palestrante: {id: 4, nome: "Ana Palestrante", email: "ana@exemplo.com"}
            evento: {titulo: "Semana de SI", status: aprovado, local: "IFNMG - Campus Almenara", organizador_id: 2}
      404:
        description: Atividade não encontrada
    """
    conexao = conectar()
    atividade = conexao.execute("SELECT * FROM atividades WHERE id = ?", (id,)).fetchone()
    if atividade is None:
        conexao.close()
        return jsonify({"erro": "atividade não encontrada"}), 404

    evento = conexao.execute(
        "SELECT * FROM eventos WHERE id = ?", (atividade["evento_id"],)
    ).fetchone()
    conexao.close()

    return jsonify(montar_atividade(atividade, evento)), 200


# ENCERRAR ATIVIDADE (usado pelo Orquestrador)
@app.route("/atividades/<int:id>/status", methods=["PATCH"])
@requer_papel("organizador")
def mudar_status_atividade(id):
    """Organizador dono do evento marca a atividade como encerrada.
    ---
    tags: [Atividades]
    security: [{Bearer: []}]
    parameters:
      - in: path
        name: id
        type: integer
        required: true
      - in: body
        name: body
        required: true
        schema:
          type: object
          required: [status]
          properties:
            status: {type: string, enum: [encerrada]}
    responses:
      200:
        description: Atividade encerrada (repetir não é erro)
      400:
        description: Status diferente de encerrada
      403:
        description: Quem chama não é o dono do evento
      404:
        description: Atividade não encontrada
    """
    dados = request.get_json(silent=True)
    if not isinstance(dados, dict) or dados.get("status") != "encerrada":
        return jsonify({"erro": 'só é aceito {"status": "encerrada"}'}), 400

    organizador_id = usuario_id_do_token()
    if organizador_id is None:
        return jsonify({"erro": "Identificação do organizador inválida"}), 401

    conexao = conectar()
    atividade = conexao.execute("SELECT * FROM atividades WHERE id = ?", (id,)).fetchone()
    if atividade is None:
        conexao.close()
        return jsonify({"erro": "atividade não encontrada"}), 404

    evento = conexao.execute(
        "SELECT * FROM eventos WHERE id = ?", (atividade["evento_id"],)
    ).fetchone()
    if evento is None or evento["organizador_id"] != organizador_id:
        conexao.close()
        return jsonify({"erro": "só o organizador do evento pode encerrar a atividade"}), 403

    conexao.execute("UPDATE atividades SET status = 'encerrada' WHERE id = ?", (id,))
    conexao.commit()
    atualizada = conexao.execute("SELECT * FROM atividades WHERE id = ?", (id,)).fetchone()
    conexao.close()

    return jsonify(montar_atividade(atualizada, evento)), 200


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5004, debug=True)
