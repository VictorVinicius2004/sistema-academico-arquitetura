import sqlite3
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
PASTA_DADOS = BASE_DIR / "data"
PASTA_DADOS.mkdir(exist_ok=True)
DATABASE = PASTA_DADOS / "eventos.db"


def conectar():
    conexao = sqlite3.connect(DATABASE)
    conexao.row_factory = sqlite3.Row
    return conexao


def criar_tabela():
    conexao = conectar()

    conexao.execute("""
        CREATE TABLE IF NOT EXISTS eventos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            titulo TEXT NOT NULL,
            descricao TEXT NOT NULL,
            data TEXT NOT NULL,
            local TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'pendente',
            organizador_id INTEGER NOT NULL
        )
    """)

    # Atividades de cada evento (arquitetura, seção 2.6 / ADR-006)
    conexao.execute("""
        CREATE TABLE IF NOT EXISTS atividades (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            evento_id INTEGER NOT NULL,
            titulo TEXT NOT NULL,
            tipo TEXT NOT NULL,
            inicio TEXT NOT NULL,
            fim TEXT NOT NULL,
            carga_horaria INTEGER NOT NULL,
            vagas INTEGER,
            palestrante_id INTEGER NOT NULL,
            palestrante_nome TEXT NOT NULL,
            palestrante_email TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'aberta'
        )
    """)

    # Seed de demonstração (contrato 2.1), com IDs fixos
    conexao.execute("""
        INSERT OR IGNORE INTO eventos
        (id, titulo, descricao, data, local, status, organizador_id)
        VALUES (1, 'Semana de SI', 'Semana de Sistemas de Informação do IFNMG Campus Almenara',
                '2027-10-20', 'IFNMG - Campus Almenara', 'aprovado', 2)
    """)

    conexao.execute("""
        INSERT OR IGNORE INTO atividades
        (id, evento_id, titulo, tipo, inicio, fim, carga_horaria, vagas,
         palestrante_id, palestrante_nome, palestrante_email, status)
        VALUES (1, 1, 'Introdução a DevOps', 'palestra', '2027-10-20T19:00:00',
                '2027-10-20T20:30:00', 90, 40, 4, 'Ana Palestrante',
                'ana@exemplo.com', 'aberta')
    """)

    conexao.commit()
    conexao.close()


if __name__ == "__main__":
    criar_tabela()
    print("Banco de dados criado com sucesso!")
