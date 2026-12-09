import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api";

const VAZIO = { titulo: "", descricao: "", data: "", local: "" };

export default function MeusEventos() {
  const [eventos, setEventos] = useState([]);
  const [form, setForm] = useState(VAZIO);
  const [erro, setErro] = useState("");
  const [ok, setOk] = useState("");

  async function carregar() {
    try {
      setEventos(await api("GET", "/eventos/meus"));
    } catch (e) {
      setErro(e.message);
    }
  }

  useEffect(() => { carregar(); }, []);

  function mudar(campo) {
    return (e) => setForm({ ...form, [campo]: e.target.value });
  }

  async function criar(e) {
    e.preventDefault();
    setErro("");
    setOk("");
    try {
      await api("POST", "/eventos", form);
      setForm(VAZIO);
      setOk("Evento criado. Ele fica pendente até o admin aprovar.");
      carregar();
    } catch (e) {
      setErro(e.message);
    }
  }

  return (
    <main className="container">
      <h1>Meus eventos</h1>
      {erro && <p className="erro">{erro}</p>}
      {ok && <p className="ok">{ok}</p>}

      {eventos.length === 0 ? (
        <p>Você ainda não criou nenhum evento.</p>
      ) : (
        <table>
          <thead><tr><th>Título</th><th>Data</th><th>Status</th><th></th></tr></thead>
          <tbody>
            {eventos.map((ev) => (
              <tr key={ev.id}>
                <td>{ev.titulo}</td>
                <td>{ev.data}</td>
                <td>{ev.status}</td>
                <td>
                  {ev.status === "aprovado" && (
                    <Link to={`/organizador/eventos/${ev.id}`}>Atividades</Link>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}

      <h2>Novo evento</h2>
      <form onSubmit={criar}>
        <label>
          Título
          <input value={form.titulo} onChange={mudar("titulo")} required />
        </label>
        <label>
          Descrição
          <textarea value={form.descricao} onChange={mudar("descricao")} required />
        </label>
        <label>
          Data
          <input type="date" value={form.data} onChange={mudar("data")} required />
        </label>
        <label>
          Local
          <input value={form.local} onChange={mudar("local")} required />
        </label>
        <button type="submit">Criar evento</button>
      </form>
    </main>
  );
}
