import os
import sys
import sqlite3
from datetime import datetime, timezone
import requests
from flask import Flask, request, jsonify, g
from flasgger import Swagger

#importando o comum/auth.py 
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.abspath(os.path.join(BASE_DIR, ".."))
for path in (BASE_DIR, ROOT_DIR):
    if path not in sys.path:
        sys.path.insert(0, path)

from comum.auth import requer_papel

app = Flask(__name__)
app.config["SWAGGER"] = {"title": "EventHub - ms-inscricoes", "uiversion": 3}
Swagger(app)
DB_PATH = os.getenv("DB_PATH", os.path.join(BASE_DIR, "inscricoes.db"))
URL_EVENTOS = os.getenv("URL_EVENTOS", "http://localhost:5004")

#criando a conexão e criação da tabela isolada 

def get_db():
    ponte = sqlite3.connect(DB_PATH)
    ponte.row_factory = sqlite3.Row
    return ponte

def init_db():
    with get_db() as ponte:
        ponte.execute(
            """
            CREATE TABLE IF NOT EXISTS inscricoes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                atividade_id INTEGER NOT NULL,
                evento_id INTEGER NOT NULL,
                usuario_id INTEGER NOT NULL,
                nome TEXT NOT NULL,
                email TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'ativa',
                presente INTEGER NOT NULL DEFAULT 0,
                data TEXT NOT NULL,
                UNIQUE (atividade_id, usuario_id)
            )
            """
        )
        ponte.executemany(
            "INSERT OR IGNORE INTO inscricoes "
            "(id, atividade_id, evento_id, usuario_id, nome, email, status, presente, data) "
            "VALUES (?, ?, ?, ?, ?, ?, 'ativa', 0, ?)",
            [
                (1, 1, 1, 3, "Eric", "eric@ifnmg.edu.br", "2027-10-01T10:00:00"),
                (2, 1, 1, 5, "Pâmella", "pamella@ifnmg.edu.br", "2027-10-01T10:00:00"),
            ],
        )
        ponte.commit()

#formatação do retorno da resposta 

def formatar_inscricao(linha):
    return {
        "id": linha["id"],
        "atividade_id": linha["atividade_id"],
        "evento_id": linha["evento_id"],
        "usuario_id": linha["usuario_id"],
        "nome": linha["nome"],
        "email": linha["email"],
        "status": linha["status"],
        "presente": bool(linha["presente"]),
        "data": linha["data"],
    }

#função para buscar ativiade no banco de dados
def buscar_atividades(atividade_id):
    try:
        r = requests.get(f"{URL_EVENTOS}/atividades/{atividade_id}",
                         headers={"Authorization": request.headers.get("Authorization", "")},
                         timeout=5)
        return r.status_code, r.json()
    except (requests.RequestException, ValueError):
        return 503, None

def e_dono(atividade):
    #o admin não passa pela regra do dono (contrato, seção 2)
    if g.usuario.get("papel") == "admin":
        return True
    return atividade["evento"]["organizador_id"] == int(g.usuario["sub"])


def erro_atividade(status):
    #traduz o status do ms-eventos em resposta de erro. Devolve None se deu 200
    if status == 200:
        return None
    if status == 404:
        return jsonify({"erro": "atividade não encontrada"}), 404
    return jsonify({"erro": "serviço de eventos indisponível"}), 503

#verifica se o serviço está no ar 
@app.get("/health")
def health():
    """
    Verifica se o serviço está no ar
    ---
    tags:
      - Saúde
    responses:
      200:
        description: Serviço no ar
    """
    return jsonify({"status": "ok", "servico": "ms-inscricoes"}), 200

#função para cadastrar uma nova inscrição (chamada pelo Orquestrador)
@app.post("/inscricoes")
@requer_papel("participante")
def criar_inscricao():
    """
    Cria a inscrição do participante na atividade (contrato 6.2)
    ---
    tags:
      - Inscrições
    description: Chamada pelo Orquestrador, que repassa o token. usuario_id, nome e email saem do token.
    parameters:
      - in: header
        name: Authorization
        type: string
        required: true
        description: Bearer <token de participante>
      - in: body
        name: inscricao
        required: true
        schema:
          type: object
          required: [atividade_id, evento_id]
          properties:
            atividade_id:
              type: integer
              example: 1
            evento_id:
              type: integer
              example: 1
            vagas:
              type: integer
              example: 40
              description: null significa sem limite
    responses:
      201:
        description: Inscrição criada ou reativada (contrato 6.3)
      400:
        description: Corpo inválido
      409:
        description: Já inscrito nesta atividade
      422:
        description: Vagas esgotadas
    """
    dados = request.get_json(silent=True) or {}
    atividade_id = dados.get("atividade_id")
    evento_id = dados.get("evento_id")

    vagas = dados.get("vagas")

    if atividade_id is None or evento_id is None:
        return jsonify({"erro": "atividade_id e evento_id são obrigatórios"}), 400

    if not isinstance(atividade_id, int) or not isinstance(evento_id, int):
        return jsonify({"erro": "atividade_id e evento_id devem ser numéricos"}), 400

    if vagas is not None and not isinstance(vagas, int):
        return jsonify({"erro": "vagas deve ser numérico ou nulo"}), 400

    usuario_id = int(g.usuario["sub"])
    nome = g.usuario["nome"]
    email = g.usuario["email"]

    with get_db() as ponte:
        #bloqueia se já tiver inscrição ativa na mesma atividade
        ativa = ponte.execute(
            """
            SELECT id FROM inscricoes
            WHERE atividade_id = ? AND usuario_id = ? AND status = 'ativa'
            """,
            (atividade_id, usuario_id),
        ).fetchone()

        if ativa:
            return jsonify({"erro": "participante já inscrito nesta atividade"}), 409

    #bloqueia se a atividade já está lotada. 
    #esta checagem vem antes de reativar ou inserir, para quem cancelou não voltar com a atividade cheia
        if vagas is not None:
            ocupadas = ponte.execute(
                """
                SELECT COUNT(*) FROM inscricoes
                WHERE atividade_id = ? AND status = 'ativa'
                """,
                (atividade_id,),
            ).fetchone()[0]

            if ocupadas >= vagas:
                return jsonify({"erro": "vagas esgotadas"}), 422

        agora = datetime.now(timezone.utc).isoformat()

    #caso a pessoa já cancelou antes, procura a inscrição cancelada. O UNIQUE (atividade_id, usuario_id) não deixa inserir uma segunda linha para ela
        cancelada = ponte.execute(
            """
            SELECT id FROM inscricoes
            WHERE atividade_id = ? AND usuario_id = ? AND status = 'cancelada'
            """,
            (atividade_id, usuario_id),
        ).fetchone()

        if cancelada:
            #coloquei p reativa a mesma linha. Zera presente e atualiza a data para não herdar a presença da inscrição antiga
            ponte.execute(
                """
                UPDATE inscricoes SET status = 'ativa', presente = 0, data = ?
                WHERE id = ?
                """,
                (agora, cancelada["id"]),
            )
            inscricao_id = cancelada["id"]
        else:
            #mudei o INSERT agora grava atividade_id, nome e email, as colunas novas da tabela
            cursor = ponte.execute(
                """
                INSERT INTO inscricoes (atividade_id, evento_id, usuario_id, nome, email, status, presente, data)
                VALUES (?, ?, ?, ?, ?, 'ativa', 0, ?)
                """,
                (atividade_id, evento_id, usuario_id, nome, email, agora),
            )
            inscricao_id = cursor.lastrowid
        ponte.commit()

        #mudei a busca pelo inscricao_id e não mais por cursor.lastrowid, porque a linha pode ter vindo de uma reativação
        nova = ponte.execute(
            "SELECT * FROM inscricoes WHERE id = ?",
            (inscricao_id,),
        ).fetchone()

    return jsonify(formatar_inscricao(nova)), 201

#lista as inscrições do participante logado, com os dados da atividade
#esta rota fica ANTES da /inscricoes/<int:id> para manter a organização do guia
@app.get("/inscricoes/minhas")
@requer_papel("participante")
def minhas_inscricoes():
    """
    Lista as inscrições do participante logado (contrato 6.5)
    ---
    tags:
      - Inscrições
    parameters:
      - in: header
        name: Authorization
        type: string
        required: true
        description: Bearer <token de participante>
    responses:
      200:
        description: Lista de inscrições com atividade_titulo, inicio e atividade_status (null se o ms-eventos estiver fora)
      401:
        description: Token ausente ou inválido
      403:
        description: Papel diferente de participante
    """
    with get_db() as ponte:
        linhas = ponte.execute(
            "SELECT * FROM inscricoes WHERE usuario_id = ? ORDER BY id",
            (int(g.usuario["sub"]),),
        ).fetchall()

    #guarda as atividades já buscadas para não chamar o ms-eventos duas vezes pela mesma
    atividades = {}
    resultado = []
    for linha in linhas:
        atividade_id = linha["atividade_id"]
        if atividade_id not in atividades:
            status, atividade = buscar_atividades(atividade_id)
            atividades[atividade_id] = atividade if status == 200 else None
        atividade = atividades[atividade_id]

        item = formatar_inscricao(linha)
        item["atividade_titulo"] = atividade["titulo"] if atividade else None
        item["inicio"] = atividade["inicio"] if atividade else None
        item["atividade_status"] = atividade["status"] if atividade else None
        resultado.append(item)

    return jsonify(resultado), 200


@app.get("/inscricoes/<int:id>")
@requer_papel("participante", "organizador", "admin")
def detalhar_inscricao(id):
    """
    Detalha uma inscrição
    ---
    tags:
      - Inscrições
    parameters:
      - in: header
        name: Authorization
        type: string
        required: true
        description: Bearer <token>
      - in: path
        name: id
        type: integer
        required: true
    responses:
      200:
        description: Objeto inscrição (contrato 6.3)
      403:
        description: Participante tentando ver inscrição de outra pessoa
      404:
        description: Inscrição não encontrada
    """
    with get_db() as ponte:
        inscricao = ponte.execute(
            "SELECT * FROM inscricoes WHERE id = ?",
            (id,),
        ).fetchone()

    if not inscricao:
        return jsonify({"erro": "inscrição não encontrada"}), 404

    if g.usuario.get("papel") == "participante":
        if inscricao["usuario_id"] != int(g.usuario["sub"]):
            return jsonify({"erro": "Acesso negado"}), 403

    return jsonify(formatar_inscricao(inscricao)), 200


#muda o status da incrição para cancelada, porem nao apaga pra caso o usuario queira se reeinscrever
@app.delete("/inscricoes/<int:id>")
@requer_papel("participante")
def cancelar_inscricao(id):
    """
    Cancela a inscrição do participante (contrato 6.7)
    ---
    tags:
      - Inscrições
    parameters:
      - in: header
        name: Authorization
        type: string
        required: true
        description: Bearer <token de participante>
      - in: path
        name: id
        type: integer
        required: true
    responses:
      200:
        description: Inscrição com status cancelada
      400:
        description: Inscrição já cancelada ou atividade encerrada
      403:
        description: Inscrição de outro participante
      404:
        description: Inscrição não encontrada
      503:
        description: ms-eventos fora do ar
    """
    with get_db() as ponte:
        inscricao = ponte.execute(
            "SELECT * FROM inscricoes WHERE id = ?",
            (id,),
        ).fetchone()

    if not inscricao:
        return jsonify({"erro": "inscrição não encontrada"}), 404

    if inscricao["usuario_id"] != int(g.usuario["sub"]):
        return jsonify({"erro": "Acesso negado: inscrição de outro participante"}), 403

    if inscricao["status"] == "cancelada":
        return jsonify({"erro": "inscrição já está cancelada"}), 400

    #não deixa cancelar depois que a atividade foi encerrada
    status, atividade = buscar_atividades(inscricao["atividade_id"])
    erro = erro_atividade(status)
    if erro:
        return erro
    if atividade["status"] == "encerrada":
        return jsonify({"erro": "atividade já encerrada"}), 400

    with get_db() as ponte:
        #não apaga a nada, apenas altera o status para cancelada
        ponte.execute(
            "UPDATE inscricoes SET status = 'cancelada' WHERE id = ?",
            (id,),
        )
        ponte.commit()

        atualizada = ponte.execute(
            "SELECT * FROM inscricoes WHERE id = ?",
            (id,),
        ).fetchone()

    return jsonify(formatar_inscricao(atualizada)), 200


#lista de chamada: inscrições ativas de uma atividade
@app.get("/inscricoes")
@requer_papel("organizador", "admin")
def listar_inscritos():
    """
    Lista as inscrições ativas de uma atividade (contrato 6.4)
    ---
    tags:
      - Inscrições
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
      - in: query
        name: presente
        type: integer
        required: false
        description: 1 para trazer só os presentes (usado no encerramento)
    responses:
      200:
        description: Lista de objetos inscrição (contrato 6.3)
      400:
        description: Falta atividade_id
      403:
        description: Não é o organizador dono do evento
      404:
        description: Atividade não encontrada
      503:
        description: ms-eventos fora do ar
    """
    atividade_id = request.args.get("atividade_id", type=int)
    if atividade_id is None:
        return jsonify({"erro": "parâmetro atividade_id é obrigatório"}), 400

    status, atividade = buscar_atividades(atividade_id)
    erro = erro_atividade(status)
    if erro:
        return erro
    if not e_dono(atividade):
        return jsonify({"erro": "só o organizador do evento pode ver a lista"}), 403

    sql = "SELECT * FROM inscricoes WHERE atividade_id = ? AND status = 'ativa'"
    if request.args.get("presente") == "1":
        sql += " AND presente = 1"
    sql += " ORDER BY nome"

    with get_db() as ponte:
        linhas = ponte.execute(sql, (atividade_id,)).fetchall()

    return jsonify([formatar_inscricao(linha) for linha in linhas]), 200


@app.patch("/inscricoes/<int:id>/presenca")
@requer_papel("organizador")
def registrar_presenca(id):
    """
    Marca presença na inscrição (contrato 6.6). Repetir não é erro.
    ---
    tags:
      - Inscrições
    parameters:
      - in: header
        name: Authorization
        type: string
        required: true
        description: Bearer <token do organizador dono do evento>
      - in: path
        name: id
        type: integer
        required: true
    responses:
      200:
        description: Inscrição com presente=true
      400:
        description: Inscrição cancelada ou atividade encerrada
      403:
        description: Não é o organizador dono do evento
      404:
        description: Inscrição não encontrada
      503:
        description: ms-eventos fora do ar
    """
    with get_db() as ponte:
        inscricao = ponte.execute(
            "SELECT * FROM inscricoes WHERE id = ?",
            (id,),
        ).fetchone()

    if not inscricao:
        return jsonify({"erro": "inscrição não encontrada"}), 404

    if inscricao["status"] == "cancelada":
        return jsonify({"erro": "não é possível registrar presença em inscrição cancelada"}), 400

    status, atividade = buscar_atividades(inscricao["atividade_id"])
    erro = erro_atividade(status)
    if erro:
        return erro
    if not e_dono(atividade):
        return jsonify({"erro": "só o organizador do evento pode marcar presença"}), 403
    if atividade["status"] == "encerrada":
        return jsonify({"erro": "atividade já encerrada"}), 400

    with get_db() as ponte:
        ponte.execute(
            "UPDATE inscricoes SET presente = 1 WHERE id = ?",
            (id,),
        )
        ponte.commit()

        atualizada = ponte.execute(
            "SELECT * FROM inscricoes WHERE id = ?",
            (id,),
        ).fetchone()

    return jsonify(formatar_inscricao(atualizada)), 200

init_db()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5005, debug=True)
