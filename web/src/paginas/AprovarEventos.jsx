import { useEffect, useState } from "react";
import { api } from "../api";

export default function AprovarEventos() {
  const [eventos, setEventos] = useState([]);
  const [erro, setErro] = useState("");
  const [ok, setOk] = useState("");

  async function carregar() {
    try {
      setEventos(await api("GET", "/eventos?status=pendente"));
    } catch (e) {
      setErro(e.message);
    }
  }

  useEffect(() => { carregar(); }, []);

  async function aprovar(evento) {
    setErro("");
    setOk("");
    try {
      await api("PATCH", `/eventos/${evento.id}/aprovar`);
      setOk(`"${evento.titulo}" aprovado.`);
      carregar();
    } catch (e) {
      setErro(e.message);
    }
  }

  return (
    <main className="container">
      <h1>Aprovar eventos</h1>
      {erro && <p className="erro">{erro}</p>}
      {ok && <p className="ok">{ok}</p>}

      {eventos.length === 0 ? (
        <p>Nenhum evento pendente.</p>
      ) : (
        <table>
          <thead><tr><th>Título</th><th>Descrição</th><th>Data</th><th>Local</th><th></th></tr></thead>
          <tbody>
            {eventos.map((ev) => (
              <tr key={ev.id}>
                <td>{ev.titulo}</td>
                <td>{ev.descricao}</td>
                <td>{ev.data}</td>
                <td>{ev.local}</td>
                <td><button onClick={() => aprovar(ev)}>Aprovar</button></td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </main>
  );
}
