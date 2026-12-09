# Orquestrador - porta 5003
# Fluxos que passam por mais de um servico: inscricao e encerramento da atividade.
# Com SIMULADO=1 finge os outros servicos, menos a Notificacao.

import os
import sys

import requests
from flask import Flask, request, jsonify, g
from flasgger import Swagger

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
from comum.auth import requer_papel  # noqa: E402

app = Flask(__name__)
app.config["SWAGGER"] = {"title": "EventHub - Orquestrador", "uiversion": 3}
Swagger(app)

URL_EVENTOS = os.getenv("URL_EVENTOS", "http://localhost:5004")
URL_INSCRICOES = os.getenv("URL_INSCRICOES", "http://localhost:5005")
URL_NOTIFICACAO = os.getenv("URL_NOTIFICACAO", "http://localhost:5002")
URL_CERTIFICADOS = os.getenv("URL_CERTIFICADOS", "http://localhost:5006")
URL_MATERIAIS = os.getenv("URL_MATERIAIS", "http://localhost:5007")

SIMULADO = os.getenv("SIMULADO") == "1"
TIMEOUT = 5


class ServicoIndisponivel(Exception):
    pass


def chamar(metodo, url, nome_servico, **kwargs):
    # repassa o token de quem chamou e devolve (status, json)
    try:
        r = requests.request(metodo, url, headers={"Authorization": request.headers["Authorization"]},
                             timeout=TIMEOUT, **kwargs)
        return r.status_code, (r.json() if r.content else None)
    except (requests.RequestException, ValueError) as exc:
        raise ServicoIndisponivel(nome_servico) from exc


def e_numero(valor):
    # bool tambem e int no Python
    return isinstance(valor, int) and not isinstance(valor, bool)


def buscar_atividade(atividade_id):
    if SIMULADO:
        # 1 aberta, 2 evento pendente, 3 encerrada, 4 ja inscrito, 5 sem vaga
        if atividade_id not in (1, 2, 3, 4, 5):
            return 404, {"erro": "atividade não encontrada"}
        return 200, {"id": atividade_id, "evento_id": 1, "titulo": "Introdução a DevOps",
                     "inicio": "2027-10-20T14:00:00", "carga_horaria": 90, "vagas": 40,
                     "status": "encerrada" if atividade_id == 3 else "aberta",
                     "palestrante": {"id": 4, "nome": "Ana Palestrante", "email": "ana@exemplo.com"},
                     "evento": {"titulo": "Semana de SI", "organizador_id": 2,
                                "status": "pendente" if atividade_id == 2 else "aprovado"}}
    return chamar("GET", f"{URL_EVENTOS}/atividades/{atividade_id}", "ms-eventos")


def criar_inscricao(atividade):
    if SIMULADO:
        if atividade["id"] == 4:
            return 409, {"erro": "participante já inscrito nesta atividade"}
        if atividade["id"] == 5:
            return 422, {"erro": "vagas esgotadas"}
        return 201, {"id": 15}
    return chamar("POST", f"{URL_INSCRICOES}/inscricoes", "ms-inscricoes",
                  json={"atividade_id": atividade["id"], "evento_id": atividade["evento_id"],
                        "vagas": atividade["vagas"]})


def listar_presentes(atividade_id):
    if SIMULADO:
        return 200, [{"usuario_id": 3, "nome": "Eric", "email": "eric@ifnmg.edu.br"}]
    return chamar("GET", f"{URL_INSCRICOES}/inscricoes", "ms-inscricoes",
                  params={"atividade_id": atividade_id, "presente": 1})


def emitir_lote(lote):
    if SIMULADO:
        emitidos = [{**p, "codigo": f"EH-SIMUL00{p['usuario_id']}"} for p in lote["pessoas"]]
        return 200, {"emitidos": emitidos, "ja_existiam": []}
    return chamar("POST", f"{URL_CERTIFICADOS}/certificados/lote", "ms-certificados", json=lote)


def marcar_encerrada(atividade_id):
    if SIMULADO:
        return 200, {}
    return chamar("PATCH", f"{URL_EVENTOS}/atividades/{atividade_id}/status", "ms-eventos",
                  json={"status": "encerrada"})


def buscar_materiais(atividade_id):
    # devolve a lista ou None se o ms-materiais falhar
    if SIMULADO:
        return [{"titulo": "Slides da palestra", "link": "https://drive.google.com/slides-devops"}]
    try:
        status, materiais = chamar("GET", f"{URL_MATERIAIS}/materiais", "ms-materiais",
                                   params={"atividade_id": atividade_id})
        return materiais if status == 200 else None
    except ServicoIndisponivel:
        return None


def apagar_materiais(atividade_id):
    if SIMULADO:
        return True
    try:
        status, _ = chamar("DELETE", f"{URL_MATERIAIS}/materiais", "ms-materiais",
                           params={"atividade_id": atividade_id})
        return status == 204
    except ServicoIndisponivel:
        return False


def notificar(destinatario, mensagem):
    # se falhar, o fluxo continua (ADR-004)
    try:
        status, _ = chamar("POST", f"{URL_NOTIFICACAO}/notificacoes", "notificacao",
                           json={"destinatario": destinatario, "mensagem": mensagem})
        return status == 201
    except ServicoIndisponivel:
        return False


@app.get("/health")
def health():
    return jsonify({"status": "ok", "servico": "orquestrador", "simulado": SIMULADO}), 200


@app.post("/inscricoes")
@requer_papel("participante")
def inscrever():
    """
    Inscreve o participante na atividade e envia a confirmação
    ---
    tags:
      - Orquestrador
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
          required: [atividade_id]
          properties:
            atividade_id:
              type: integer
              example: 1
    responses:
      201:
        description: Inscrição feita (notificado=false se a Notificação falhou)
      400:
        description: Sem atividade_id, evento não aprovado ou atividade encerrada
      401:
        description: Token inválido
      403:
        description: Só participantes
      404:
        description: Atividade não encontrada
      409:
        description: Já inscrito
      422:
        description: Vagas esgotadas
      503:
        description: Serviço fora do ar
    """
    atividade_id = (request.get_json(silent=True) or {}).get("atividade_id")
    if not e_numero(atividade_id):
        return jsonify({"erro": "atividade_id (número) é obrigatório"}), 400

    try:
        status, atividade = buscar_atividade(atividade_id)
        if status == 404:
            return jsonify({"erro": "atividade não encontrada"}), 404
        if status != 200:
            raise ServicoIndisponivel("ms-eventos")
        if atividade["evento"]["status"] != "aprovado":
            return jsonify({"erro": "evento não aprovado"}), 400
        if atividade["status"] != "aberta":
            return jsonify({"erro": "atividade já encerrada"}), 400

        status, inscricao = criar_inscricao(atividade)
        if status in (400, 409, 422):
            return jsonify(inscricao), status
        if status != 201:
            raise ServicoIndisponivel("ms-inscricoes")
    except ServicoIndisponivel as exc:
        return jsonify({"erro": f"serviço indisponível: {exc}"}), 503

    notificado = notificar(g.usuario["email"],
                           f'Inscrição confirmada na atividade "{atividade["titulo"]}" ({atividade["inicio"]}).')

    return jsonify({"inscricao_id": inscricao["id"], "atividade_id": atividade_id,
                    "evento_id": atividade["evento_id"], "status": "ativa", "notificado": notificado}), 201


@app.post("/encerramentos")
@requer_papel("organizador")
def encerrar():
    """
    Encerra a atividade, emite os certificados e envia o material aos presentes
    ---
    tags:
      - Orquestrador
    description: O material é apagado depois de enviado. Pode ser chamado de novo se algo falhar.
    parameters:
      - in: header
        name: Authorization
        type: string
        required: true
        description: Bearer <token do organizador dono do evento>
      - in: body
        name: encerramento
        required: true
        schema:
          type: object
          required: [atividade_id]
          properties:
            atividade_id:
              type: integer
              example: 1
    responses:
      200:
        description: Resumo (emitidos, ja_existiam, notificados, materiais_enviados, materiais_pendentes)
      400:
        description: Sem atividade_id
      401:
        description: Token inválido
      403:
        description: Não é o organizador do evento
      404:
        description: Atividade não encontrada
      503:
        description: Serviço fora do ar (pode encerrar de novo)
    """
    atividade_id = (request.get_json(silent=True) or {}).get("atividade_id")
    if not e_numero(atividade_id):
        return jsonify({"erro": "atividade_id (número) é obrigatório"}), 400

    try:
        status, atividade = buscar_atividade(atividade_id)
        if status == 404:
            return jsonify({"erro": "atividade não encontrada"}), 404
        if status != 200:
            raise ServicoIndisponivel("ms-eventos")
        if atividade["evento"]["organizador_id"] != int(g.usuario["sub"]):
            return jsonify({"erro": "só o organizador do evento pode encerrar"}), 403

        status, presentes = listar_presentes(atividade_id)
        if status != 200:
            raise ServicoIndisponivel("ms-inscricoes")

        pessoas = [{"usuario_id": p["usuario_id"], "nome": p["nome"], "email": p["email"],
                    "tipo": "participante"} for p in presentes]
        pal = atividade["palestrante"]
        pessoas.append({"usuario_id": pal["id"], "nome": pal["nome"], "email": pal["email"],
                        "tipo": "palestrante"})

        status, lote = emitir_lote({
            "atividade_id": atividade_id,
            "atividade_titulo": atividade["titulo"],
            "evento_titulo": atividade["evento"]["titulo"],
            "data_atividade": atividade["inicio"][:10],
            "carga_horaria": atividade["carga_horaria"],
            "pessoas": pessoas,
        })
        if status != 200:
            raise ServicoIndisponivel("ms-certificados")

        status, _ = marcar_encerrada(atividade_id)
        if status != 200:
            raise ServicoIndisponivel("ms-eventos")
    except ServicoIndisponivel as exc:
        return jsonify({"erro": f"serviço indisponível: {exc}. Tente encerrar de novo."}), 503

    materiais = buscar_materiais(atividade_id)
    texto_material = ""
    if materiais:
        links = "; ".join(f'{m["titulo"]}: {m["link"]}' for m in materiais)
        texto_material = f' Material da atividade "{atividade["titulo"]}": {links}.'

    notificados = 0
    materiais_enviados = 0
    falhou = False
    for c in lote["emitidos"] + lote["ja_existiam"]:
        novo = c in lote["emitidos"]
        mensagem = ""
        if novo:
            mensagem = f'Seu certificado da atividade "{atividade["titulo"]}" está disponível. Código: {c["codigo"]}.'
        if c["tipo"] == "participante":
            mensagem += texto_material
        if not mensagem:
            continue  # ja recebeu o certificado e nao ha material

        ok = notificar(c["email"], mensagem.strip())
        if novo and ok:
            notificados += 1
        if texto_material and c["tipo"] == "participante":
            if ok:
                materiais_enviados += 1
            else:
                falhou = True

    # so apaga o material se chegou a todos; senao fica para o proximo encerramento
    pendente = materiais is None or falhou
    if materiais and not falhou:
        pendente = not apagar_materiais(atividade_id)

    return jsonify({"atividade_id": atividade_id, "emitidos": len(lote["emitidos"]),
                    "ja_existiam": len(lote["ja_existiam"]), "notificados": notificados,
                    "materiais_enviados": materiais_enviados, "materiais_pendentes": pendente}), 200


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5003, debug=True)
