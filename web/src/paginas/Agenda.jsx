import { useEffect, useState } from "react";
import { api } from "../api";

const TIPOS = {
  palestra: "Palestra",
  minicurso: "Minicurso",
  gincana: "Gincana",
  roda_de_conversa: "Roda de conversa",
  outro: "Outro",
};

function formatarData(texto) {
  return texto ? texto.slice(0, 16).replace("T", " ") : "";
}

export default function Agenda() {
  const [eventos, setEventos] = useState([]);
  const [erro, setErro] = useState("");
  const [mensagens, setMensagens] = useState({}); // atividade_id -> {tipo, texto}

  async function carregar() {
    try {
      const lista = await api("GET", "/eventos");
      const comAtividades = await Promise.all(
        lista.map(async (e) => ({
          ...e,
          atividades: await api("GET", `/eventos/${e.id}/atividades`),
        }))
      );
      setEventos(comAtividades);
    } catch (e) {
      setErro(e.message);
    }
  }

  useEffect(() => { carregar(); }, []);

  async function inscrever(atividadeId) {
    try {
      await api("POST", "/inscricoes", { atividade_id: atividadeId });
      setMensagens((m) => ({ ...m, [atividadeId]: { tipo: "ok", texto: "Inscrição confirmada" } }));
    } catch (e) {
      setMensagens((m) => ({ ...m, [atividadeId]: { tipo: "erro", texto: e.message } }));
    }
  }

  return (
    <main className="container">
      <h1>Agenda</h1>
      {erro && <p className="erro">{erro}</p>}
      {eventos.length === 0 && !erro && <p>Nenhum evento aprovado no momento.</p>}

      {eventos.map((evento) => (
        <section key={evento.id}>
          <h2>{evento.titulo}</h2>
          <p>{evento.data} · {evento.local}</p>
          {evento.atividades.length === 0 ? (
            <p>Este evento ainda não tem atividades.</p>
          ) : (
            <table>
              <thead>
                <tr><th>Atividade</th><th>Tipo</th><th>Início</th><th>Palestrante</th><th>Vagas</th><th></th></tr>
              </thead>
              <tbody>
                {evento.atividades.map((a) => (
                  <tr key={a.id}>
                    <td>{a.titulo}</td>
                    <td>{TIPOS[a.tipo] || a.tipo}</td>
                    <td>{formatarData(a.inicio)}</td>
                    <td>{a.palestrante.nome}</td>
                    <td>{a.vagas ?? "Sem limite"}</td>
                    <td>
                      {a.status === "aberta" ? (
                        <button onClick={() => inscrever(a.id)}>Inscrever</button>
                      ) : (
                        "Encerrada"
                      )}
                      {mensagens[a.id] && (
                        <p className={mensagens[a.id].tipo}>{mensagens[a.id].texto}</p>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </section>
      ))}
    </main>
  );
}
