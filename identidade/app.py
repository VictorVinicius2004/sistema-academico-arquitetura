import os
import sys
import sqlite3
from datetime import datetime, timedelta, timezone
import jwt
from flask import Flask, request, jsonify, g
from werkzeug.security import generate_password_hash, check_password_hash
from flasgger import Swagger

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
from comum.auth import requer_papel  # noqa: E402

app = Flask(__name__)
app.config["SWAGGER"] = {"title": "EventHub Serviço de Identidade", "uiversion": 3}
Swagger(app)

DB_PATH = os.getenv("DB_PATH", os.path.join(os.path.dirname(__file__), "identidade.db"))
JWT_SECRET = os.getenv("JWT_SECRET", "40028922funkdoyudiquevaidaplaystation3")

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    with get_db() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS usuarios (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nome TEXT NOT NULL,
                email TEXT NOT NULL UNIQUE,
                senha_hash TEXT NOT NULL,
                papel TEXT NOT NULL CHECK (papel IN ('admin', 'organizador', 'participante'))
            )
            """
        )
        usuarios_seed = [
            (1, "Carlos Admin", "admin@ifnmg.edu.br", generate_password_hash("121345"), "admin"),
            (2, "André Organizador", "andre@ifnmg.edu.br", generate_password_hash("andrezinho"), "organizador"),
            (3, "Eric", "eric@ifnmg.edu.br", generate_password_hash("80028922"), "participante"),
            (4, "Ana Palestrante", "ana@exemplo.com", generate_password_hash("ana12345"), "participante"),
            (5, "Pâmella", "pamella@ifnmg.edu.br", generate_password_hash("pamella123"), "participante"),
        ]
        conn.executemany(
            "INSERT OR IGNORE INTO usuarios (id, nome, email, senha_hash, papel) VALUES (?, ?, ?, ?, ?)",
            usuarios_seed,
        )


@app.get("/health")
def health():
    return jsonify({"status": "ok", "servico": "identidade"}), 200


@app.post("/auth/login")
def login():
    """Autentica usuário e emite token JWT
    ---
    tags:
      - Autenticação
    parameters:
      - in: body
        name: body
        required: true
        schema:
          type: object
          required: [email, senha]
          properties:
            email:
              type: string
            senha:
              type: string
    responses:
      200:
        description: Token JWT emitido
      401:
        description: Credenciais inválidas
    """
    dados = request.get_json(silent=True) or {}
    email = (dados.get("email") or "").strip().lower()
    senha = dados.get("senha") or ""

    with get_db() as conn:
        usuario = conn.execute("SELECT * FROM usuarios WHERE email = ?", (email,)).fetchone()

    if not usuario or not check_password_hash(usuario["senha_hash"], senha):
        return jsonify({"erro": "E-mail ou senha inválidos"}), 401

    exp = datetime.now(timezone.utc) + timedelta(hours=24)
    payload = {
        "sub": str(usuario["id"]),
        "nome": usuario["nome"],
        "email": usuario["email"],
        "papel": usuario["papel"],
        "exp": int(exp.timestamp()),
    }
    token = jwt.encode(payload, JWT_SECRET, algorithm="HS256")
    return jsonify({"token": token}), 200


@app.post("/auth/cadastro")
def cadastro_publico():
    """Cadastro público de participante
    ---
    tags:
      - Autenticação
    parameters:
      - in: body
        name: body
        required: true
        schema:
          type: object
          required: [nome, email, senha]
          properties:
            nome:
              type: string
            email:
              type: string
            senha:
              type: string
    responses:
      201:
        description: Participante cadastrado com sucesso
      400:
        description: Campos obrigatórios ausentes ou senha menor que 6 caracteres
      409:
        description: E-mail já cadastrado
    """
    dados = request.get_json(silent=True) or {}
    nome = (dados.get("nome") or "").strip()
    email = (dados.get("email") or "").strip().lower()
    senha = dados.get("senha") or ""

    if not nome or not email or not senha:
        return jsonify({"erro": "nome, email e senha são obrigatórios"}), 400
    if len(senha) < 6:
        return jsonify({"erro": "a senha deve ter pelo menos 6 caracteres"}), 400

    senha_hash = generate_password_hash(senha)
    try:
        with get_db() as conn:
            cur = conn.execute(
                "INSERT INTO usuarios (nome, email, senha_hash, papel) VALUES (?, ?, ?, 'participante')",
                (nome, email, senha_hash),
            )
            novo_id = cur.lastrowid
    except sqlite3.IntegrityError:
        return jsonify({"erro": "E-mail já cadastrado"}), 409

    return jsonify({"id": novo_id, "nome": nome, "email": email, "papel": "participante"}), 201


@app.post("/usuarios")
@requer_papel("admin")
def criar_usuario():
    """Cadastra um novo usuário (uso restrito ao admin)
    ---
    tags:
      - Usuários
    parameters:
      - in: body
        name: body
        required: true
        schema:
          type: object
          required: [nome, email, senha, papel]
          properties:
            nome:
              type: string
            email:
              type: string
            senha:
              type: string
            papel:
              type: string
    responses:
      201:
        description: Usuário criado
      400:
        description: Dados inválidos
      403:
        description: Acesso negado
      409:
        description: E-mail já cadastrado
    """
    dados = request.get_json(silent=True) or {}
    nome = (dados.get("nome") or "").strip()
    email = (dados.get("email") or "").strip().lower()
    senha = dados.get("senha") or ""
    papel = (dados.get("papel") or "").strip()

    if not nome or not email or not senha or papel not in ("admin", "organizador", "participante"):
        return jsonify({"erro": "Dados inválidos ou papel não permitido"}), 400

    senha_hash = generate_password_hash(senha)
    try:
        with get_db() as conn:
            cur = conn.execute(
                "INSERT INTO usuarios (nome, email, senha_hash, papel) VALUES (?, ?, ?, ?)",
                (nome, email, senha_hash, papel),
            )
            novo_id = cur.lastrowid
    except sqlite3.IntegrityError:
        return jsonify({"erro": "E-mail já cadastrado"}), 409

    return jsonify({"id": novo_id, "nome": nome, "email": email, "papel": papel}), 201


@app.get("/usuarios")
@requer_papel("admin", "organizador")
def listar_usuarios():
    """Lista todos os usuários (admin) ou busca por e-mail (admin e organizador)
    ---
    tags:
      - Usuários
    parameters:
      - in: query
        name: email
        type: string
        required: false
        description: E-mail exato do usuário para busca de palestrante
    responses:
      200:
        description: Lista de usuários
      403:
        description: Acesso negado
    """
    email = (request.args.get("email") or "").strip().lower()
    if email:
        with get_db() as conn:
            rows = conn.execute(
                "SELECT id, nome, email, papel FROM usuarios WHERE email = ?",
                (email,),
            ).fetchall()
        return jsonify([dict(r) for r in rows]), 200

    if g.usuario.get("papel") != "admin":
        return jsonify({"erro": "Acesso negado"}), 403

    with get_db() as conn:
        rows = conn.execute("SELECT id, nome, email, papel FROM usuarios").fetchall()
    return jsonify([dict(r) for r in rows]), 200


init_db()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5001, debug=True)