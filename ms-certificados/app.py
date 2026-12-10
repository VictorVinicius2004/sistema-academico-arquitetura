import os
import sys
import sqlite3
import secrets
import string
from datetime import datetime, timedelta, timezone

from flask import Flask, request, jsonify, g
from flasgger import Swagger

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
from comum.auth import requer_papel  # noqa: E402

app = Flask(__name__)
app.config["SWAGGER"] = {"title": "EventHub - ms-certificados", "uiversion": 3}
Swagger(app)

DB_PATH = os.getenv("DB_PATH", os.path.join(os.path.dirname(__file__), "certificados.db"))

TIPOS_VALIDOS = ("participante", "palestrante")
ALFABETO = string.ascii_uppercase + string.digits
FUSO_BRASIL = timezone(timedelta(hours=-3))
TENTATIVAS_CODIGO = 5


def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_db()
    with conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS certificados (
                codigo TEXT PRIMARY KEY,
                usuario_id INTEGER NOT NULL,
                atividade_id INTEGER NOT NULL,
                tipo TEXT NOT NULL,
                nome TEXT NOT NULL,
                atividade_titulo TEXT NOT NULL,
                evento_titulo TEXT NOT NULL,
                carga_horaria INTEGER NOT NULL,
                data_atividade TEXT NOT NULL,
                data_emissao TEXT NOT NULL,
                UNIQUE (usuario_id, atividade_id, tipo)
            )
        """)
    conn.close()


def novo_codigo():
    """EH- seguido de 8 letras maiúsculas e dígitos (contrato 8.1)."""
    return "EH-" + "".join(secrets.choice(ALFABETO) for _ in range(8))


def agora():
    return datetime.now(FUSO_BRASIL).strftime("%Y-%m-%dT%H:%M:%S")


def e_inteiro(valor):
    return isinstance(valor, int) and not isinstance(valor, bool)


def texto(valor):
    return valor.strip() if isinstance(valor, str) else ""


def formatar_certificado(linha):
    """Objeto certificado do contrato 8.2."""
    return {
        "codigo": linha["codigo"],
        "usuario_id": linha["usuario_id"],
        "atividade_id": linha["atividade_id"],
        "tipo": linha["tipo"],
        "nome": linha["nome"],
        "atividade_titulo": linha["atividade_titulo"],
        "evento_titulo": linha["evento_titulo"],
        "carga_horaria": linha["carga_horaria"],
        "data_atividade": linha["data_atividade"],
        "data_emissao": linha["data_emissao"],
    }


def validar_lote(dados):
    """Devolve a mensagem de erro, ou None se o corpo está certo."""
    if not e_inteiro(dados.get("atividade_id")):
        return "atividade_id é obrigatório e deve ser um número"
    for campo in ("atividade_titulo", "evento_titulo", "data_atividade"):
        if not texto(dados.get(campo)):
            return f"{campo} é obrigatório"
    carga = dados.get("carga_horaria")
    if not e_inteiro(carga) or carga < 0:
        return "carga_horaria é obrigatória e deve ser um número de minutos"
    pessoas = dados.get("pessoas")
    if not isinstance(pessoas, list) or not pessoas:
        return "pessoas deve ser uma lista com pelo menos uma pessoa"
    for i, p in enumerate(pessoas):
        if not isinstance(p, dict):
            return f"pessoas[{i}] deve ser um objeto"
        if not e_inteiro(p.get("usuario_id")):
            return f"pessoas[{i}].usuario_id é obrigatório e deve ser um número"
        if not texto(p.get("nome")):
            return f"pessoas[{i}].nome é obrigatório"
        if not texto(p.get("email")):
            return f"pessoas[{i}].email é obrigatório"
        if p.get("tipo") not in TIPOS_VALIDOS:
            return f"pessoas[{i}].tipo deve ser participante ou palestrante"
    return None


def buscar_existente(conn, usuario_id, atividade_id, tipo):
    linha = conn.execute(
        "SELECT codigo FROM certificados WHERE usuario_id = ? AND atividade_id = ? AND tipo = ?",
        (usuario_id, atividade_id, tipo),
    ).fetchone()
    return linha["codigo"] if linha else None


def emitir_ou_buscar(conn, dados, pessoa, data_emissao):
    """Devolve (codigo, novo). Não duplica: o certificado é único por (usuario, atividade, tipo)."""
    atividade_id = dados["atividade_id"]
    usuario_id = pessoa["usuario_id"]
    tipo = pessoa["tipo"]

    codigo = buscar_existente(conn, usuario_id, atividade_id, tipo)
    if codigo:
        return codigo, False

    for _ in range(TENTATIVAS_CODIGO):
        codigo = novo_codigo()
        try:
            conn.execute(
                "INSERT INTO certificados (codigo, usuario_id, atividade_id, tipo, nome, "
                "atividade_titulo, evento_titulo, carga_horaria, data_atividade, data_emissao) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (codigo, usuario_id, atividade_id, tipo, texto(pessoa["nome"]),
                 texto(dados["atividade_titulo"]), texto(dados["evento_titulo"]),
                 dados["carga_horaria"], texto(dados["data_atividade"]), data_emissao),
            )
            return codigo, True
        except sqlite3.IntegrityError:
            # Ou outra chamada ao mesmo tempo já emitiu este certificado (UNIQUE),
            # ou o código sorteado já existe (PRIMARY KEY) e sorteamos outro.
            existente = buscar_existente(conn, usuario_id, atividade_id, tipo)
            if existente:
                return existente, False

    raise RuntimeError("não foi possível gerar um código único")


init_db()


@app.get("/health")
def health():
    return jsonify({"status": "ok", "servico": "ms-certificados"}), 200


@app.post("/certificados/lote")
@requer_papel("organizador")
def emitir_lote():
    """
    Emite os certificados de uma atividade encerrada (chamada pelo Orquestrador)
    Pode ser chamada de novo com a mesma lista. Quem já tem o certificado vai para
    ja_existiam e não ganha outro.
    ---
    tags:
      - Certificados
    parameters:
      - in: header
        name: Authorization
        type: string
        required: true
        description: Bearer <token de organizador>
      - in: body
        name: lote
        required: true
        schema:
          type: object
          required: [atividade_id, atividade_titulo, evento_titulo, data_atividade, carga_horaria, pessoas]
          properties:
            atividade_id:
              type: integer
              example: 1
            atividade_titulo:
              type: string
              example: Introdução a DevOps
            evento_titulo:
              type: string
              example: Semana de SI
            data_atividade:
              type: string
              example: "2027-10-20"
            carga_horaria:
              type: integer
              description: Em minutos
              example: 90
            pessoas:
              type: array
              items:
                type: object
                required: [usuario_id, nome, email, tipo]
                properties:
                  usuario_id:
                    type: integer
                    example: 3
                  nome:
                    type: string
                    example: Eric
                  email:
                    type: string
                    example: eric@ifnmg.edu.br
                  tipo:
                    type: string
                    enum: [participante, palestrante]
                    example: participante
    responses:
      200:
        description: Certificados novos em emitidos e os que já existiam em ja_existiam
        schema:
          type: object
          properties:
            emitidos:
              type: array
              items:
                type: object
                properties:
                  codigo:
                    type: string
                    example: EH-7F3K9Q2A
                  usuario_id:
                    type: integer
                    example: 3
                  email:
                    type: string
                    example: eric@ifnmg.edu.br
                  tipo:
                    type: string
                    example: participante
            ja_existiam:
              type: array
              items:
                type: object
      400:
        description: Corpo inválido ou campo faltando
      401:
        description: Token ausente, inválido ou expirado
      403:
        description: O token não é de organizador
    """
    dados = request.get_json(silent=True)
    if not isinstance(dados, dict):
        return jsonify({"erro": "corpo JSON é obrigatório"}), 400

    erro = validar_lote(dados)
    if erro:
        return jsonify({"erro": erro}), 400

    emitidos, ja_existiam = [], []
    data_emissao = agora()

    conn = get_db()
    try:
        with conn:
            for pessoa in dados["pessoas"]:
                codigo, novo = emitir_ou_buscar(conn, dados, pessoa, data_emissao)
                item = {
                    "codigo": codigo,
                    "usuario_id": pessoa["usuario_id"],
                    "email": texto(pessoa["email"]),
                    "tipo": pessoa["tipo"],
                }
                (emitidos if novo else ja_existiam).append(item)
    except RuntimeError as exc:
        return jsonify({"erro": str(exc)}), 500
    finally:
        conn.close()

    return jsonify({"emitidos": emitidos, "ja_existiam": ja_existiam}), 200


@app.get("/certificados/meus")
@requer_papel()
def meus_certificados():
    """
    Lista os certificados do usuário do token
    Também usada pelo ms-materiais para saber se a pessoa participou da atividade.
    ---
    tags:
      - Certificados
    parameters:
      - in: header
        name: Authorization
        type: string
        required: true
        description: Bearer <token de qualquer usuário>
    responses:
      200:
        description: Lista de certificados (vazia se o usuário não tem nenhum)
        schema:
          type: array
          items:
            type: object
            properties:
              codigo:
                type: string
                example: EH-7F3K9Q2A
              usuario_id:
                type: integer
                example: 3
              atividade_id:
                type: integer
                example: 1
              tipo:
                type: string
                example: participante
              nome:
                type: string
                example: Eric
              atividade_titulo:
                type: string
                example: Introdução a DevOps
              evento_titulo:
                type: string
                example: Semana de SI
              carga_horaria:
                type: integer
                example: 90
              data_atividade:
                type: string
                example: "2027-10-20"
              data_emissao:
                type: string
                example: "2027-10-20T16:00:00"
      401:
        description: Token ausente, inválido ou expirado
    """
    conn = get_db()
    linhas = conn.execute(
        "SELECT * FROM certificados WHERE usuario_id = ? ORDER BY data_atividade DESC, codigo",
        (int(g.usuario["sub"]),),
    ).fetchall()
    conn.close()
    return jsonify([formatar_certificado(l) for l in linhas]), 200


@app.get("/certificados/validar/<string:codigo>")
def validar_certificado(codigo):
    """
    Validação pública de um certificado pelo código (sem token)
    Não devolve e-mail nem IDs, porque a rota é pública.
    ---
    tags:
      - Certificados
    parameters:
      - in: path
        name: codigo
        type: string
        required: true
        example: EH-7F3K9Q2A
    responses:
      200:
        description: Certificado válido
        schema:
          type: object
          properties:
            valido:
              type: boolean
              example: true
            nome:
              type: string
              example: Eric
            tipo:
              type: string
              example: participante
            atividade_titulo:
              type: string
              example: Introdução a DevOps
            evento_titulo:
              type: string
              example: Semana de SI
            carga_horaria:
              type: integer
              example: 90
            data_atividade:
              type: string
              example: "2027-10-20"
      404:
        description: Código não encontrado
        schema:
          type: object
          properties:
            valido:
              type: boolean
              example: false
            erro:
              type: string
              example: certificado não encontrado
    """
    conn = get_db()
    cert = conn.execute(
        "SELECT * FROM certificados WHERE codigo = ?", (codigo.strip().upper(),)
    ).fetchone()
    conn.close()

    if not cert:
        return jsonify({"valido": False, "erro": "certificado não encontrado"}), 404

    return jsonify({
        "valido": True,
        "nome": cert["nome"],
        "tipo": cert["tipo"],
        "atividade_titulo": cert["atividade_titulo"],
        "evento_titulo": cert["evento_titulo"],
        "carga_horaria": cert["carga_horaria"],
        "data_atividade": cert["data_atividade"],
    }), 200


@app.get("/certificados/<string:codigo>")
@requer_papel()
def consultar_certificado(codigo):
    """
    Consulta um certificado (só o dono)
    ---
    tags:
      - Certificados
    parameters:
      - in: header
        name: Authorization
        type: string
        required: true
        description: Bearer <token do dono do certificado>
      - in: path
        name: codigo
        type: string
        required: true
        example: EH-7F3K9Q2A
    responses:
      200:
        description: Objeto certificado (contrato 8.2)
      401:
        description: Token ausente, inválido ou expirado
      403:
        description: O certificado é de outra pessoa
      404:
        description: Certificado não encontrado
    """
    conn = get_db()
    cert = conn.execute(
        "SELECT * FROM certificados WHERE codigo = ?", (codigo.strip().upper(),)
    ).fetchone()
    conn.close()

    if not cert:
        return jsonify({"erro": "certificado não encontrado"}), 404
    if cert["usuario_id"] != int(g.usuario["sub"]):
        return jsonify({"erro": "este certificado não pertence a você"}), 403

    return jsonify(formatar_certificado(cert)), 200


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5006)
