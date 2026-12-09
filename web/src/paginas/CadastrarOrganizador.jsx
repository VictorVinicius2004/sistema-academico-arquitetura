import { useState } from "react";
import { api } from "../api";

export default function CadastrarOrganizador() {
  const [nome, setNome] = useState("");
  const [email, setEmail] = useState("");
  const [senha, setSenha] = useState("");
  const [erro, setErro] = useState("");
  const [ok, setOk] = useState("");

  async function enviar(e) {
    e.preventDefault();
    setErro("");
    setOk("");
    try {
      await api("POST", "/usuarios", { nome, email, senha, papel: "organizador" });
      setOk("Organizador cadastrado com sucesso.");
      setNome("");
      setEmail("");
      setSenha("");
    } catch (err) {
      setErro(err.message);
    }
  }

  return (
    <main className="container">
      <h1>Cadastrar organizador</h1>
      {erro && <p className="erro">{erro}</p>}
      {ok && <p className="ok">{ok}</p>}
      <form onSubmit={enviar}>
        <label>
          Nome
          <input type="text" value={nome} onChange={(e) => setNome(e.target.value)} required />
        </label>
        <label>
          E-mail
          <input type="email" value={email} onChange={(e) => setEmail(e.target.value)} required />
        </label>
        <label>
          Senha
          <input type="password" minLength={6} value={senha} onChange={(e) => setSenha(e.target.value)} required />
        </label>
        <button type="submit">Cadastrar</button>
      </form>
    </main>
  );
}