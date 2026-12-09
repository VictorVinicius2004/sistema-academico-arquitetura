import { useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api";

export default function Cadastro() {
  const [nome, setNome] = useState("");
  const [email, setEmail] = useState("");
  const [senha, setSenha] = useState("");
  const [erro, setErro] = useState("");
  const [sucesso, setSucesso] = useState(false);

  async function enviar(e) {
    e.preventDefault();
    setErro("");
    setSucesso(false);
    try {
      await api("POST", "/auth/cadastro", { nome, email, senha });
      setSucesso(true);
      setNome("");
      setEmail("");
      setSenha("");
    } catch (err) {
      setErro(err.message);
    }
  }

  return (
    <main className="container">
      <h1>Cadastro</h1>
      {erro && <p className="erro">{erro}</p>}
      {sucesso && (
        <p className="ok">
          Cadastro feito, <Link to="/login">faça login</Link>.
        </p>
      )}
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
          Senha (mínimo 6 caracteres)
          <input type="password" minLength={6} value={senha} onChange={(e) => setSenha(e.target.value)} required />
        </label>
        <button type="submit">Cadastrar</button>
      </form>
    </main>
  );
}