import os
import requests
from flask import Flask, request, jsonify
from flasgger import Swagger
import jwt

app = Flask(__name__)
app.config["SWAGGER"] = {"title": "EventHub API Gateway", "uiversion": 3}
Swagger(app)

JWT_SECRET = os.getenv("JWT_SECRET", "40028922funkdoyudiquevaidaplaystation3")
URL_IDENTIDADE = os.getenv("URL_IDENTIDADE", "http://localhost:5001")
URL_NOTIFICACAO = os.getenv("URL_NOTIFICACAO", "http://localhost:5002")
URL_ORQUESTRADOR = os.getenv("URL_ORQUESTRADOR", "http://localhost:5003")
URL_EVENTOS = os.getenv("URL_EVENTOS", "http://localhost:5004")
URL_INSCRICOES = os.getenv("URL_INSCRICOES", "http://localhost:5005")
URL_CERTIFICADOS = os.getenv("URL_CERTIFICADOS", "http://localhost:5006")
URL_MATERIAIS = os.getenv("URL_MATERIAIS", "http://localhost:5007")


def resolver_destino(path: str, method: str):
    primeiro = path.split("/")[0]
    if primeiro in ("auth", "usuarios"):
        return URL_IDENTIDADE
    if primeiro in ("eventos", "atividades"):
        return URL_EVENTOS
    if primeiro == "inscricoes" and path == "inscricoes" and method == "POST":
        return URL_ORQUESTRADOR
    if primeiro == "inscricoes":
        return URL_INSCRICOES
    if primeiro == "encerramentos":
        return URL_ORQUESTRADOR
    if primeiro == "certificados":
        return URL_CERTIFICADOS
    if primeiro == "materiais":
        return URL_MATERIAIS
    return None


@app.get("/health")
def health():
    return jsonify({"status": "ok", "servico": "gateway"}), 200


@app.route("/<path:path>", methods=["GET", "POST", "PUT", "PATCH", "DELETE"])
def proxy(path):
    rota_publica = (
        (request.method == "POST" and path in ("auth/login", "auth/cadastro"))
        or (request.method == "GET" and path.startswith("certificados/validar/"))
    )

    if not rota_publica:
        auth_header = request.headers.get("Authorization", "")
        if not auth_header.startswith("Bearer "):
            return jsonify({"erro": "Token ausente ou mal formatado"}), 401
        token = auth_header.split(" ", 1)[1].strip()
        try:
            jwt.decode(token, JWT_SECRET, algorithms=["HS256"])
        except jwt.ExpiredSignatureError:
            return jsonify({"erro": "Token expirado"}), 401
        except jwt.InvalidTokenError:
            return jsonify({"erro": "Token inválido"}), 401

    destino = resolver_destino(path, request.method)
    if not destino:
        return jsonify({"erro": "Rota não encontrada"}), 404

    url = f"{destino}/{path}"
    headers = {k: v for k, v in request.headers if k.lower() != "host"}

    try:
        resp = requests.request(
            method=request.method,
            url=url,
            headers=headers,
            params=request.args,
            data=request.get_data(),
            timeout=5,
        )
        return (
            resp.content,
            resp.status_code,
            {"Content-Type": resp.headers.get("Content-Type", "application/json")},
        )
    except requests.RequestException:
        return jsonify({"erro": "Serviço de destino indisponível"}), 503


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)