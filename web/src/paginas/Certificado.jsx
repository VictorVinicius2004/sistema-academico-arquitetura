import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api } from "../api";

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

// Texto do certificado (contrato, tabela 8.4)
function textoDoCertificado(c) {
  const acao = c.tipo === "palestrante" ? "ministrou a atividade" : "participou da atividade";
  return `Certificamos que ${c.nome} ${acao} "${c.atividade_titulo}", parte do evento ` +
    `${c.evento_titulo}, realizada em ${formatarData(c.data_atividade)}, ` +
    `com carga horária de ${formatarHoras(c.carga_horaria)}.`;
}

const estiloCertificado = {
  border: "3px double #1f4e8c",
  borderRadius: "8px",
  padding: "3rem 2.5rem",
  textAlign: "center",
  background: "#fff",
  color: "#1b1b1b",
  // O Pico.css troca a cor do texto no modo escuro; o certificado fica sempre escuro sobre branco.
  "--pico-color": "#1b1b1b",
  "--pico-muted-color": "#444",
  "--pico-card-background-color": "#fff",
};

export default function Certificado() {
  const { codigo } = useParams();
  const [certificado, setCertificado] = useState(null);
  const [erro, setErro] = useState("");
  const [materiais, setMateriais] = useState([]);
  const [erroMateriais, setErroMateriais] = useState("");

  useEffect(() => {
    async function carregar() {
      let dados;
      try {
        dados = await api("GET", `/certificados/${codigo}`);
        setCertificado(dados);
      } catch (e) {
        setErro(e.message);
        return;
      }
      // O material não pode impedir o certificado de aparecer.
      try {
        setMateriais(await api("GET", `/materiais?atividade_id=${dados.atividade_id}`));
      } catch (e) {
        setErroMateriais(e.message);
      }
    }
    carregar();
  }, [codigo]);

  if (erro) {
    return (
      <main className="container">
        <p className="erro">{erro}</p>
        <Link to="/meus-certificados">Voltar para Meus certificados</Link>
      </main>
    );
  }

  if (!certificado) {
    return <main className="container"><p>Carregando...</p></main>;
  }

  const linkValidacao = `${window.location.origin}/validar/${certificado.codigo}`;

  return (
    <main className="container">
      <p className="nao-imprimir">
        <Link to="/meus-certificados">← Meus certificados</Link>
      </p>

      <article style={estiloCertificado}>
        <p style={{ margin: 0, fontSize: "1rem" }}>
          Instituto Federal do Norte de Minas Gerais, Campus Almenara
        </p>
        <p style={{ margin: "0.25rem 0 2rem", fontSize: "1rem" }}>{certificado.evento_titulo}</p>

        <h1 style={{ fontSize: "2.6rem", letterSpacing: "0.3rem", margin: "0 0 2rem", color: "#1f4e8c" }}>
          CERTIFICADO
        </h1>

        <p style={{ fontSize: "1.35rem", lineHeight: 1.7, margin: "0 auto 2.5rem", maxWidth: "46rem" }}>
          {textoDoCertificado(certificado)}
        </p>

        <footer style={{ fontSize: "0.9rem", borderTop: "1px solid #ccc", paddingTop: "1rem", background: "none" }}>
          <p style={{ margin: 0 }}>
            Código: <strong>{certificado.codigo}</strong> · Emitido em {formatarData(certificado.data_emissao)}
          </p>
          <p style={{ margin: 0 }}>Valide em {linkValidacao}</p>
        </footer>
      </article>

      <p className="nao-imprimir">
        <button onClick={() => window.print()}>Imprimir / salvar PDF</button>
      </p>

      <section className="nao-imprimir">
        <h2>Material da atividade</h2>
        {erroMateriais && <p className="erro">{erroMateriais}</p>}
        {!erroMateriais && materiais.length === 0 && <p>O palestrante ainda não enviou material.</p>}
        {materiais.length > 0 && (
          <ul>
            {materiais.map((m) => (
              <li key={m.id}>
                <a href={m.link} target="_blank" rel="noreferrer">{m.titulo}</a>
              </li>
            ))}
          </ul>
        )}
      </section>
    </main>
  );
}
