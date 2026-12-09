import { useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api";

export default function Login() {
  const [email, setEmail] = useState("");
  const [senha, setSenha] = useState("");
  const [erro, setErro] = useState("");

  async function enviar(e) {
    e.preventDefault();
    setErro("");
    try {
      const r = await api("POST", "/auth/login", { email, senha });
      localStorage.setItem("token", r.token);
      window.location.href = "/";
    } catch (err) {
      setErro(err.message);
    }
  }

  return (
    <main className="container">
      <h1>Entrar</h1>
      {erro && <p className="erro">{erro}</p>}
      <form onSubmit={enviar}>
        <label>
          E-mail
          <input type="email" value={email} onChange={(e) => setEmail(e.target.value)} required />
        </label>
        <label>
          Senha
          <input type="password" value={senha} onChange={(e) => setSenha(e.target.value)} required />
        </label>
        <button type="submit">Entrar</button>
      </form>
      <p>Não tem conta? <Link to="/cadastro">Cadastre-se</Link></p>
    </main>
  );
}