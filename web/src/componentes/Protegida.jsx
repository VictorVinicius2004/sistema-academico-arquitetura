import { Navigate } from "react-router-dom";
import { getUsuario } from "../api";

export default function Protegida({ papeis, children }) {
  const usuario = getUsuario();
  if (!usuario) return <Navigate to="/login" />;
  if (papeis && !papeis.includes(usuario.papel)) {
    return (
      <main className="container">
        <p className="erro">Sem permissão para esta página.</p>
      </main>
    );
  }
  return children;
}