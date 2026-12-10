import { useEffect, useState } from "react";
import { api } from "../api";

export default function MinhasPalestras() {
  const [atividades, setAtividades] = useState(null);
  const [materiais, setMateriais] = useState({});
  const [form, setForm] = useState({});
  const [erro, setErro] = useState("");
  const [ok, setOk] = useState("");

  async function carregar() {
    try {
      const lista = await api("GET", "/atividades/minhas-palestras");
      const mats = {};
      for (const a of lista) {
        if (a.status !== "encerrada") mats[a.id] = await api("GET", `/materiais?atividade_id=${a.id}`);
      }
      setMateriais(mats);
      setAtividades(lista);
    } catch (err) {
      setErro(err.message);
      setAtividades([]);
    }
  }

  useEffect(() => {
    carregar();
  }, []);

  // form guarda {titulo, link} por atividade, para um formulário não mexer no outro
  function mudar(id, campo, valor) {
    setForm({ ...form, [id]: { ...form[id], [campo]: valor } });
  }

  async function enviar(e, id) {
    e.preventDefault();
    setErro("");
    setOk("");
    try {
      await api("POST", "/materiais", { atividade_id: id, ...form[id] });
      setForm({ ...form, [id]: {} });
      setOk("Material cadastrado.");
      carregar();
    } catch (err) {
      setErro(err.message);
    }
  }

  async function apagar(id) {
    if (!window.confirm("Apagar este material?")) return;
    setErro("");
    setOk("");
    try {
      await api("DELETE", `/materiais/${id}`);
      carregar();
    } catch (err) {
      setErro(err.message);
    }
  }

  if (atividades === null) return <main className="container"><p>Carregando...</p></main>;

  return (
    <main className="container">
      <h1>Minhas palestras</h1>
      <p>
        Os links cadastrados aqui são enviados por e-mail aos participantes presentes quando a
        atividade é encerrada.
      </p>
      {erro && <p className="erro">{erro}</p>}
      {ok && <p className="ok">{ok}</p>}
      {atividades.length === 0 && <p>Você não é palestrante de nenhuma atividade.</p>}

      {atividades.map((a) => (
        <article key={a.id}>
          <header>
            <strong>{a.titulo}</strong> · {a.evento_titulo} · {a.inicio?.replace("T", " ")}
          </header>

          {a.status === "encerrada" ? (
            <p>Atividade encerrada. O material já foi enviado aos presentes.</p>
          ) : (
            <>
              {materiais[a.id]?.length === 0 && <p>Nenhum material cadastrado.</p>}
              <ul>
                {materiais[a.id]?.map((m) => (
                  <li key={m.id}>
                    <a href={m.link} target="_blank" rel="noreferrer">{m.titulo}</a>{" "}
                    <button className="outline secondary" onClick={() => apagar(m.id)}>Apagar</button>
                  </li>
                ))}
              </ul>

              <form onSubmit={(e) => enviar(e, a.id)}>
                <label>
                  Título
                  <input type="text" placeholder="Slides da palestra" value={form[a.id]?.titulo || ""}
                    onChange={(e) => mudar(a.id, "titulo", e.target.value)} required />
                </label>
                <label>
                  Link
                  <input type="url" placeholder="https://..." value={form[a.id]?.link || ""}
                    onChange={(e) => mudar(a.id, "link", e.target.value)} required />
                </label>
                <button type="submit">Adicionar material</button>
              </form>
            </>
          )}
        </article>
      ))}
    </main>
  );
}
