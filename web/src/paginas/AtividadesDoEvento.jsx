import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api } from "../api";

const TIPOS = [
  ["palestra", "Palestra"],
  ["minicurso", "Minicurso"],
  ["gincana", "Gincana"],
  ["roda_de_conversa", "Roda de conversa"],
  ["outro", "Outro"],
];

const VAZIO = {
  titulo: "",
  tipo: "palestra",
  inicio: "",
  fim: "",
  horas: "",
  vagas: "",
  palestrante_email: "",
};

function formatarData(texto) {
  return texto ? texto.slice(0, 16).replace("T", " ") : "";
}

// datetime-local devolve "2027-10-21T09:00"; o back guarda com segundos
function comSegundos(valor) {
  return valor.length === 16 ? `${valor}:00` : valor;
}

export default function AtividadesDoEvento() {
  const { id } = useParams();
  const [evento, setEvento] = useState(null);
  const [atividades, setAtividades] = useState([]);
  const [form, setForm] = useState(VAZIO);
  const [erro, setErro] = useState("");
  const [ok, setOk] = useState("");

  async function carregar() {
    try {
      setEvento(await api("GET", `/eventos/${id}`));
      setAtividades(await api("GET", `/eventos/${id}/atividades`));
    } catch (e) {
      setErro(e.message);
    }
  }

  useEffect(() => { carregar(); }, [id]);

  function mudar(campo) {
    return (e) => setForm({ ...form, [campo]: e.target.value });
  }

  async function criar(e) {
    e.preventDefault();
    setErro("");
    setOk("");
    try {
      await api("POST", `/eventos/${id}/atividades`, {
        titulo: form.titulo,
        tipo: form.tipo,
        inicio: comSegundos(form.inicio),
        fim: comSegundos(form.fim),
        carga_horaria: Math.round(Number(form.horas) * 60), // horas -> minutos
        vagas: form.vagas === "" ? null : Number(form.vagas),
        palestrante_email: form.palestrante_email,
      });
      setForm(VAZIO);
      setOk("Atividade criada.");
      carregar();
    } catch (e) {
      setErro(e.message);
    }
  }

  return (
    <main className="container">
      <h1>Atividades {evento ? `— ${evento.titulo}` : ""}</h1>
      {erro && <p className="erro">{erro}</p>}
      {ok && <p className="ok">{ok}</p>}

      {atividades.length === 0 ? (
        <p>Este evento ainda não tem atividades.</p>
      ) : (
        <table>
          <thead>
            <tr><th>Atividade</th><th>Tipo</th><th>Início</th><th>Palestrante</th><th>Vagas</th><th>Status</th><th></th></tr>
          </thead>
          <tbody>
            {atividades.map((a) => (
              <tr key={a.id}>
                <td>{a.titulo}</td>
                <td>{a.tipo}</td>
                <td>{formatarData(a.inicio)}</td>
                <td>{a.palestrante.nome}</td>
                <td>{a.vagas ?? "Sem limite"}</td>
                <td>{a.status}</td>
                <td>
                  <Link to={`/organizador/atividades/${a.id}/chamada`}>Lista de chamada</Link>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}

      <h2>Nova atividade</h2>
      <form onSubmit={criar}>
        <label>
          Título
          <input value={form.titulo} onChange={mudar("titulo")} required />
        </label>
        <label>
          Tipo
          <select value={form.tipo} onChange={mudar("tipo")}>
            {TIPOS.map(([valor, nome]) => (
              <option key={valor} value={valor}>{nome}</option>
            ))}
          </select>
        </label>
        <div className="grid">
          <label>
            Início
            <input type="datetime-local" value={form.inicio} onChange={mudar("inicio")} required />
          </label>
          <label>
            Fim
            <input type="datetime-local" value={form.fim} onChange={mudar("fim")} required />
          </label>
        </div>
        <div className="grid">
          <label>
            Carga horária (horas)
            <input type="number" min="0.5" step="0.5" value={form.horas} onChange={mudar("horas")} required />
          </label>
          <label>
            Vagas (vazio = sem limite)
            <input type="number" min="1" value={form.vagas} onChange={mudar("vagas")} />
          </label>
        </div>
        <label>
          E-mail do palestrante (precisa ter cadastro)
          <input type="email" value={form.palestrante_email} onChange={mudar("palestrante_email")} required />
        </label>
        <button type="submit">Criar atividade</button>
      </form>
    </main>
  );
}
