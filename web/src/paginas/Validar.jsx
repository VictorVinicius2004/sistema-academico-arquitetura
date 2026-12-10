import { useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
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

export default function Validar() {
  const { codigo } = useParams();
  const navigate = useNavigate();
  const [campo, setCampo] = useState(codigo || "");
  const [resultado, setResultado] = useState(null);
  const [naoEncontrado, setNaoEncontrado] = useState(false);
  const [erro, setErro] = useState("");
  const [validando, setValidando] = useState(false);

  // Página pública: o código pode vir no link impresso no certificado.
  useEffect(() => {
    if (!codigo) return;
    setCampo(codigo);
    validar(codigo);
  }, [codigo]);

  async function validar(valor) {
    setResultado(null);
    setNaoEncontrado(false);
    setErro("");
    setValidando(true);
    try {
      setResultado(await api("GET", `/certificados/validar/${encodeURIComponent(valor)}`));
    } catch (e) {
      if (e.message.toLowerCase().includes("não encontrado") || e.message.includes("404")) {
        setNaoEncontrado(true);
      } else {
        setErro(e.message);
      }
    } finally {
      setValidando(false);
    }
  }

  function enviar(evento) {
    evento.preventDefault();
    const valor = campo.trim().toUpperCase();
    if (!valor) return;
    if (valor === (codigo || "").toUpperCase()) {
      validar(valor);
    } else {
      navigate(`/validar/${valor}`);
    }
  }

  return (
    <main className="container">
      <h1>Validar certificado</h1>
      <p>Digite o código que aparece no rodapé do certificado.</p>

      <form onSubmit={enviar}>
        <fieldset role="group">
          <input
            name="codigo"
            placeholder="EH-XXXXXXXX"
            value={campo}
            onChange={(e) => setCampo(e.target.value)}
            aria-label="Código do certificado"
          />
          <button type="submit" disabled={validando}>Validar</button>
        </fieldset>
      </form>

      {validando && <p>Validando...</p>}
      {erro && <p className="erro">{erro}</p>}
      {naoEncontrado && <p className="erro">✗ Certificado não encontrado</p>}

      {resultado && (
        <article>
          <p className="ok"><strong>✓ Certificado válido</strong></p>
          <table>
            <tbody>
              <tr><th>Nome</th><td>{resultado.nome}</td></tr>
              <tr><th>Tipo</th><td>{TIPOS[resultado.tipo] || resultado.tipo}</td></tr>
              <tr><th>Atividade</th><td>{resultado.atividade_titulo}</td></tr>
              <tr><th>Evento</th><td>{resultado.evento_titulo}</td></tr>
              <tr><th>Data</th><td>{formatarData(resultado.data_atividade)}</td></tr>
              <tr><th>Carga horária</th><td>{formatarHoras(resultado.carga_horaria)}</td></tr>
            </tbody>
          </table>
        </article>
      )}
    </main>
  );
}
