import { useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import { api } from "../api";

export default function ListaDeChamada() {
  const { id } = useParams();
  const [atividade, setAtividade] = useState(null);
  const [inscritos, setInscritos] = useState([]);
  const [busca, setBusca] = useState("");
  const [erro, setErro] = useState("");
  const [ok, setOk] = useState("");
  const [encerrando, setEncerrando] = useState(false);

  async function carregar() {
    try {
      const [a, lista] = await Promise.all([
        api("GET", `/atividades/${id}`),
        api("GET", `/inscricoes?atividade_id=${id}`),
      ]);
      setAtividade(a);
      setInscritos(lista);
    } catch (e) {
      setErro(e.message);
    }
  }

  useEffect(() => { carregar(); }, [id]);

  async function marcarPresenca(inscricaoId) {
    setErro("");
    try {
      const atualizada = await api("PATCH", `/inscricoes/${inscricaoId}/presenca`);
      setInscritos((lista) => lista.map((i) => (i.id === inscricaoId ? atualizada : i)));
    } catch (e) {
      setErro(e.message);
    }
  }

  async function encerrar() {
    const presentes = inscritos.filter((i) => i.presente).length;
    if (!window.confirm(
      `Encerrar a atividade? ${presentes} presente(s) e o palestrante vão receber certificado. ` +
      "Depois disso não dá para marcar presença."
    )) return;

    setErro("");
    setOk("");
    setEncerrando(true);
    try {
      const r = await api("POST", "/encerramentos", { atividade_id: Number(id) });
      setOk(`${r.emitidos} certificado(s) emitido(s), ${r.notificados} notificação(ões) enviada(s).`);
      carregar();
    } catch (e) {
      setErro(e.message);
    } finally {
      setEncerrando(false);
    }
  }

  const encerrada = atividade?.status === "encerrada";
  const termo = busca.trim().toLowerCase();
  const filtrados = inscritos.filter((i) => i.nome.toLowerCase().includes(termo));
  const totalPresentes = inscritos.filter((i) => i.presente).length;

  return (
    <main className="container">
      <h1>Lista de chamada</h1>
      {atividade && (
        <p>
          <strong>{atividade.titulo}</strong>
          {atividade.evento && <> · {atividade.evento.titulo}</>}
          {" · "}{totalPresentes} de {inscritos.length} presente(s)
        </p>
      )}
      {erro && <p className="erro">{erro}</p>}
      {ok && <p className="ok">{ok}</p>}
      {encerrada && <p><strong>Atividade encerrada.</strong></p>}

      <input
        type="search"
        placeholder="Buscar por nome"
        value={busca}
        onChange={(e) => setBusca(e.target.value)}
      />

      {filtrados.length === 0 ? (
        <p>{inscritos.length === 0 ? "Nenhum inscrito nesta atividade." : "Ninguém com esse nome."}</p>
      ) : (
        <table>
          <thead>
            <tr><th>Nome</th><th>E-mail</th><th>Presença</th></tr>
          </thead>
          <tbody>
            {filtrados.map((i) => (
              <tr key={i.id} className={i.presente ? "presente" : ""}>
                <td>{i.nome}</td>
                <td>{i.email}</td>
                <td>
                  {i.presente
                    ? "✓ presente"
                    : !encerrada && <button onClick={() => marcarPresenca(i.id)}>Presente</button>}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}

      {atividade && !encerrada && (
        <button onClick={encerrar} disabled={encerrando} aria-busy={encerrando}>
          Encerrar atividade
        </button>
      )}
    </main>
  );
}
