import { BrowserRouter, Routes, Route, Navigate } from "react-router-dom";
import { getUsuario } from "./api";
import Menu from "./componentes/Menu";
import Protegida from "./componentes/Protegida";

import Login from "./paginas/Login";
import Cadastro from "./paginas/Cadastro";
import CadastrarOrganizador from "./paginas/CadastrarOrganizador";

import Agenda from "./paginas/Agenda";
import MeusEventos from "./paginas/MeusEventos";
import AtividadesDoEvento from "./paginas/AtividadesDoEvento";
import AprovarEventos from "./paginas/AprovarEventos";

import MinhasInscricoes from "./paginas/MinhasInscricoes";
import ListaDeChamada from "./paginas/ListaDeChamada";

import MeusCertificados from "./paginas/MeusCertificados";
import Certificado from "./paginas/Certificado";
import Validar from "./paginas/Validar";

import MinhasPalestras from "./paginas/MinhasPalestras";

function Inicio() {
  const usuario = getUsuario();
  if (!usuario) return <Navigate to="/login" />;
  if (usuario.papel === "participante") return <Navigate to="/agenda" />;
  if (usuario.papel === "organizador") return <Navigate to="/organizador/eventos" />;
  if (usuario.papel === "admin") return <Navigate to="/admin/eventos" />;
  return <Navigate to="/login" />;
}

export default function App() {
  return (
    <BrowserRouter>
      <Menu />
      <Routes>
        <Route path="/" element={<Inicio />} />
        <Route path="/login" element={<Login />} />
        <Route path="/cadastro" element={<Cadastro />} />
        <Route path="/validar" element={<Validar />} />
        <Route path="/validar/:codigo" element={<Validar />} />

        <Route path="/admin/usuarios" element={<Protegida papeis={["admin"]}><CadastrarOrganizador /></Protegida>} />
        <Route path="/admin/eventos" element={<Protegida papeis={["admin"]}><AprovarEventos /></Protegida>} />

        <Route path="/agenda" element={<Protegida papeis={["participante"]}><Agenda /></Protegida>} />
        <Route path="/minhas-inscricoes" element={<Protegida papeis={["participante"]}><MinhasInscricoes /></Protegida>} />

        <Route path="/organizador/eventos" element={<Protegida papeis={["organizador"]}><MeusEventos /></Protegida>} />
        <Route path="/organizador/eventos/:id" element={<Protegida papeis={["organizador"]}><AtividadesDoEvento /></Protegida>} />
        <Route path="/organizador/atividades/:id/chamada" element={<Protegida papeis={["organizador"]}><ListaDeChamada /></Protegida>} />

        <Route path="/meus-certificados" element={<Protegida><MeusCertificados /></Protegida>} />
        <Route path="/certificado/:codigo" element={<Protegida><Certificado /></Protegida>} />
        <Route path="/minhas-palestras" element={<Protegida><MinhasPalestras /></Protegida>} />
      </Routes>
    </BrowserRouter>
  );
}