import { useEffect, useState } from "react";
import { api } from "../api";

function formatarData(iso) {
  if (!iso) return "-";
  return new Date(iso).toLocaleString("pt-BR", { dateStyle: "short", timeStyle: "short" });
}

export default function MinhasInscricoes() {
  const [itens, setItens] = useState([]);
  const [erro, setErro] = useState("");
  const [ok, setOk] = useState("");

  async function carregar() {
    try {
      setItens(await api("GET", "/inscricoes/minhas"));
    } catch (e) {
      setErro(e.message);
    }
  }

  useEffect(() => { carregar(); }, []);

  async function cancelar(id) {
    if (!window.confirm("Cancelar esta inscrição?")) return;
    setErro("");
    setOk("");
    try {
      await api("DELETE", `/inscricoes/${id}`);
      setOk("Inscrição cancelada.");
      carregar();
    } catch (e) {
      setErro(e.message);
    }
  }

  return (
    <main className="container">
      <h1>Minhas inscrições</h1>
      {erro && <p className="erro">{erro}</p>}
      {ok && <p className="ok">{ok}</p>}

      {itens.length === 0 ? (
        <p>Você ainda não se inscreveu em nenhuma atividade.</p>
      ) : (
        <table>
          <thead>
            <tr><th>Atividade</th><th>Início</th><th>Status</th><th></th></tr>
          </thead>
          <tbody>
            {itens.map((i) => (
              <tr key={i.id}>
                <td>{i.atividade_titulo ?? `Atividade ${i.atividade_id}`}</td>
                <td>{formatarData(i.inicio)}</td>
                <td>
                  {i.status === "cancelada"
                    ? "Cancelada"
                    : i.atividade_status === "encerrada"
                      ? (i.presente ? "Encerrada (presente)" : "Encerrada")
                      : "Ativa"}
                </td>
                <td>
                  {i.status === "ativa" && i.atividade_status === "aberta" && (
                    <button onClick={() => cancelar(i.id)}>Cancelar</button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </main>
  );
}
