import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api";

const TIPOS = {
  participante: "Participante",
  palestrante: "Palestrante",
};

// 90 -> "1h30min", 120 -> "2 horas", 60 -> "1 hora"
function formatarHoras(minutos) {
  const horas = Math.floor(minutos / 60);
  const resto = minutos % 60;
  if (resto === 0) return horas === 1 ? "1 hora" : `${horas} horas`;
  if (horas === 0) return `${resto} minutos`;
  return `${horas}h${String(resto).padStart(2, "0")}min`;
}

// "2027-10-20" -> "20/10/2027"
function formatarData(texto) {
  if (!texto) return "";
  const [ano, mes, dia] = texto.slice(0, 10).split("-");
  return `${dia}/${mes}/${ano}`;
}

export default function MeusCertificados() {
  const [certificados, setCertificados] = useState([]);
  const [carregando, setCarregando] = useState(true);
  const [erro, setErro] = useState("");

  useEffect(() => {
    async function carregar() {
      try {
        setCertificados(await api("GET", "/certificados/meus"));
      } catch (e) {
        setErro(e.message);
      } finally {
        setCarregando(false);
      }
    }
    carregar();
  }, []);

  return (
    <main className="container">
      <h1>Meus certificados</h1>
      {erro && <p className="erro">{erro}</p>}
      {carregando && <p>Carregando...</p>}

      {!carregando && !erro && certificados.length === 0 && (
        <p>Você ainda não tem certificados. Eles aparecem aqui quando uma atividade em que você esteve presente é encerrada.</p>
      )}

      {certificados.length > 0 && (
        <table>
          <thead>
            <tr><th>Atividade</th><th>Evento</th><th>Tipo</th><th>Data</th><th>Carga horária</th><th></th></tr>
          </thead>
          <tbody>
            {certificados.map((c) => (
              <tr key={c.codigo}>
                <td>{c.atividade_titulo}</td>
                <td>{c.evento_titulo}</td>
                <td>{TIPOS[c.tipo] || c.tipo}</td>
                <td>{formatarData(c.data_atividade)}</td>
                <td>{formatarHoras(c.carga_horaria)}</td>
                <td><Link to={`/certificado/${c.codigo}`}>Abrir</Link></td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </main>
  );
}
