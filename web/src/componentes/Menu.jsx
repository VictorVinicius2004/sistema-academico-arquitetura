import { Link } from "react-router-dom";
import { getUsuario, sair } from "../api";

export default function Menu() {
  const usuario = getUsuario();
  const papel = usuario?.papel;

  return (
    <nav className="container">
      <ul>
        <li><strong>EventHub</strong></li>
      </ul>
      <ul>
        {!usuario && (
          <>
            <li><Link to="/login">Entrar</Link></li>
            <li><Link to="/cadastro">Cadastrar</Link></li>
            <li><Link to="/validar">Validar certificado</Link></li>
          </>
        )}

        {papel === "participante" && (
          <>
            <li><Link to="/agenda">Agenda</Link></li>
            <li><Link to="/minhas-inscricoes">Minhas inscrições</Link></li>
            <li><Link to="/meus-certificados">Meus certificados</Link></li>
            <li><Link to="/minhas-palestras">Minhas palestras</Link></li>
          </>
        )}

        {papel === "organizador" && (
          <>
            <li><Link to="/organizador/eventos">Meus eventos</Link></li>
            <li><Link to="/meus-certificados">Meus certificados</Link></li>
            <li><Link to="/minhas-palestras">Minhas palestras</Link></li>
          </>
        )}

        {papel === "admin" && (
          <>
            <li><Link to="/admin/eventos">Aprovar eventos</Link></li>
            <li><Link to="/admin/usuarios">Cadastrar organizador</Link></li>
          </>
        )}

        {usuario && (
          <>
            <li><small>{usuario.nome} ({papel})</small></li>
            <li><button className="outline secondary" onClick={sair}>Sair</button></li>
          </>
        )}
      </ul>
    </nav>
  );
}