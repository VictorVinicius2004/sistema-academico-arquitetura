# ms-materiais: links de material de cada atividade.
# Guarda o material só até o encerramento: o Orquestrador envia os links aos presentes e apaga.
# Com SIMULADO=1 finge o ms-eventos.
import os
import sys
import sqlite3
from datetime import datetime, timezone

import requests
from flask import Flask, request, jsonify, g
from flasgger import Swagger

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
from comum.auth import requer_papel  # noqa: E402

app = Flask(__name__)
app.config["SWAGGER"] = {"title": "EventHub - ms-materiais", "uiversion": 3}
Swagger(app)

DB_PATH = os.getenv("DB_PATH", os.path.join(os.path.dirname(os.path.abspath(__file__)), "materiais.db"))
URL_EVENTOS = os.getenv("URL_EVENTOS", "http://localhost:5004")
SIMULADO = os.getenv("SIMULADO") == "1"


def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    os.makedirs(os.path.dirname(DB_PATH) or ".", exist_ok=True)
    with get_db() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS materiais (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                atividade_id INTEGER NOT NULL,
                titulo TEXT NOT NULL,
                link TEXT NOT NULL,
                enviado_por INTEGER NOT NULL,
                enviado_em TEXT NOT NULL
            )
        """)


def consultar(url):
    """GET repassando o token do usuário. Devolve (status, json) ou (503, None)."""
    try:
        r = requests.get(url, headers={"Authorization": request.headers.get("Authorization", "")}, timeout=5)
        return r.status_code, r.json()
    except (requests.RequestException, ValueError):
        return 503, None


def buscar_atividade(atividade_id):
    if SIMULADO:
        # 1 aberta, 2 encerrada; palestrante 4, organizador 2
        if atividade_id in (1, 2):
            return 200, {"id": atividade_id, "titulo": "Introdução a DevOps",
                         "status": "aberta" if atividade_id == 1 else "encerrada",
                         "palestrante": {"id": 4, "nome": "Ana Palestrante", "email": "ana@exemplo.com"},
                         "evento": {"titulo": "Semana de SI", "status": "aprovado", "organizador_id": 2}}
        return 404, {"erro": "atividade não encontrada"}
    return consultar(f"{URL_EVENTOS}/atividades/{atividade_id}")


def e_palestrante(atividade):
    palestrante = atividade.get("palestrante") or {}
    return palestrante.get("id") == int(g.usuario["sub"])


def e_dono(atividade):
    evento = atividade.get("evento") or {}
    return evento.get("organizador_id") == int(g.usuario["sub"])


def carregar_atividade(atividade_id):
    # devolve (atividade, None) ou (None, resposta de erro)
    status, atividade = buscar_atividade(atividade_id)
    if status == 404:
        return None, (jsonify({"erro": "atividade não encontrada"}), 404)
    if status != 200:
        return None, (jsonify({"erro": "serviço de eventos indisponível"}), 503)
    return atividade, None


@app.get("/health")
def health():
    return jsonify({"status": "ok", "servico": "ms-materiais", "simulado": SIMULADO}), 200


@app.post("/materiais")
@requer_papel()
def criar_material():
    """
    Cadastra um link de material da atividade (só o palestrante)
    ---
    tags:
      - Materiais
    parameters:
      - in: header
        name: Authorization
        type: string
        required: true
        description: Bearer <token do palestrante>
      - in: body
        name: material
        required: true
        schema:
          type: object
          required: [atividade_id, titulo, link]
          properties:
            atividade_id:
              type: integer
              example: 1
            titulo:
              type: string
              example: Slides da palestra
            link:
              type: string
              example: https://drive.google.com/arquivo
    responses:
      201:
        description: Material criado (id, atividade_id, titulo, link, enviado_por, enviado_em)
      400:
        description: Campo faltando, link sem https:// ou atividade já encerrada
      401:
        description: Token ausente, inválido ou expirado
      403:
        description: Usuário não é o palestrante da atividade
      404:
        description: Atividade não encontrada
      503:
        description: ms-eventos fora do ar
    """
    dados = request.get_json(silent=True) or {}
    atividade_id = dados.get("atividade_id")
    titulo = str(dados.get("titulo") or "").strip()
    link = str(dados.get("link") or "").strip()
    # bool é subclasse de int: sem o segundo teste, {"atividade_id": true} viraria a atividade 1
    if not isinstance(atividade_id, int) or isinstance(atividade_id, bool) or not titulo or not link:
        return jsonify({"erro": "atividade_id, titulo e link são obrigatórios"}), 400
    if not link.startswith("https://"):
        return jsonify({"erro": "o link precisa começar com https://"}), 400

    atividade, erro = carregar_atividade(atividade_id)
    if erro:
        return erro
    if not e_palestrante(atividade):
        return jsonify({"erro": "só o palestrante da atividade envia material"}), 403
    if atividade.get("status") == "encerrada":
        return jsonify({"erro": "atividade já encerrada"}), 400

    agora = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with get_db() as conn:
        cur = conn.execute(
            "INSERT INTO materiais (atividade_id, titulo, link, enviado_por, enviado_em) VALUES (?, ?, ?, ?, ?)",
            (atividade_id, titulo, link, int(g.usuario["sub"]), agora),
        )
        novo = conn.execute("SELECT * FROM materiais WHERE id = ?", (cur.lastrowid,)).fetchone()
    return jsonify(dict(novo)), 201


@app.get("/materiais")
@requer_papel()
def listar_materiais():
    """
    Lista os materiais de uma atividade (palestrante ou organizador dono do evento)
    ---
    tags:
      - Materiais
    parameters:
      - in: header
        name: Authorization
        type: string
        required: true
        description: Bearer <token>
      - in: query
        name: atividade_id
        type: integer
        required: true
        example: 1
    responses:
      200:
        description: Lista de materiais (id, atividade_id, titulo, link, enviado_por, enviado_em)
      400:
        description: Parâmetro atividade_id ausente ou inválido
      401:
        description: Token ausente, inválido ou expirado
      403:
        description: Não é o palestrante nem o organizador dono do evento
      404:
        description: Atividade não encontrada
      503:
        description: ms-eventos fora do ar
    """
    atividade_id = request.args.get("atividade_id", type=int)
    if atividade_id is None:
        return jsonify({"erro": "parâmetro atividade_id é obrigatório"}), 400

    atividade, erro = carregar_atividade(atividade_id)
    if erro:
        return erro
    if not (e_palestrante(atividade) or e_dono(atividade)):
        return jsonify({"erro": "o material é enviado por e-mail aos presentes no encerramento"}), 403

    with get_db() as conn:
        linhas = conn.execute("SELECT * FROM materiais WHERE atividade_id = ? ORDER BY id", (atividade_id,)).fetchall()
    return jsonify([dict(l) for l in linhas]), 200


@app.delete("/materiais")
@requer_papel("organizador")
def apagar_materiais_da_atividade():
    """
    Apaga o material da atividade (usado pelo Orquestrador no encerramento)
    ---
    tags:
      - Materiais
    parameters:
      - in: header
        name: Authorization
        type: string
        required: true
        description: Bearer <token do organizador dono do evento>
      - in: query
        name: atividade_id
        type: integer
        required: true
        example: 1
    responses:
      204:
        description: Material apagado
      400:
        description: Parâmetro atividade_id ausente ou inválido
      401:
        description: Token ausente, inválido ou expirado
      403:
        description: Não é organizador ou não é o dono do evento
      404:
        description: Atividade não encontrada
      503:
        description: ms-eventos fora do ar
    """
    atividade_id = request.args.get("atividade_id", type=int)
    if atividade_id is None:
        return jsonify({"erro": "parâmetro atividade_id é obrigatório"}), 400

    atividade, erro = carregar_atividade(atividade_id)
    if erro:
        return erro
    if not e_dono(atividade):
        return jsonify({"erro": "só o organizador do evento apaga o material da atividade"}), 403

    with get_db() as conn:
        conn.execute("DELETE FROM materiais WHERE atividade_id = ?", (atividade_id,))
    return "", 204


@app.delete("/materiais/<int:id>")
@requer_papel()
def apagar_material(id):
    """
    Apaga um material (só quem enviou)
    ---
    tags:
      - Materiais
    parameters:
      - in: header
        name: Authorization
        type: string
        required: true
        description: Bearer <token de quem enviou>
      - in: path
        name: id
        type: integer
        required: true
        example: 1
    responses:
      204:
        description: Material apagado
      401:
        description: Token ausente, inválido ou expirado
      403:
        description: Só quem enviou pode apagar
      404:
        description: Material não encontrado
    """
    with get_db() as conn:
        m = conn.execute("SELECT * FROM materiais WHERE id = ?", (id,)).fetchone()
        if not m:
            return jsonify({"erro": "material não encontrado"}), 404
        if m["enviado_por"] != int(g.usuario["sub"]):
            return jsonify({"erro": "só quem enviou pode apagar"}), 403
        conn.execute("DELETE FROM materiais WHERE id = ?", (id,))
    return "", 204


init_db()

if __name__ == "__main__":
    print(f"ms-materiais iniciando (SIMULADO={'sim' if SIMULADO else 'não'})", flush=True)
    app.run(host="0.0.0.0", port=5007, debug=True)
