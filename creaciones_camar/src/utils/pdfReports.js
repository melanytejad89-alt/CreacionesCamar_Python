import { jsPDF } from "jspdf";
import autoTable from "jspdf-autotable";
import { addPdfReportHeader, createPdfTableStyles, loadPdfLogo } from "./pdfStyles.js";

export const ESTADOS_PEDIDO = {
  pendiente: "Pendiente",
  confirmado: "Confirmado",
  enviado: "Enviado",
  entregado: "Entregado",
  cancelado: "Cancelado",
};

const ROLES_USUARIO = {
  admin: "Administrador",
  empleado: "Empleado",
  cliente: "Cliente",
};

function formatearEstadoPedido(estado) {
  const valor = String(estado || "pendiente");
  return ESTADOS_PEDIDO[valor.toLowerCase()] || valor;
}

export async function descargarReportePedidos(pedidos, { perspective = "admin" } = {}) {
  const logoDataUrl = await loadPdfLogo();
  const esEmpleado = perspective === "empleado";
  const documento = new jsPDF({ orientation: "landscape" });
  const filas = pedidos.map((pedido) => {
    const cliente = `${pedido.usuario?.nombres || ""} ${pedido.usuario?.apellidos || ""}`.trim() || "Sin cliente";
    const fecha = pedido.fechaPedido && !Number.isNaN(new Date(pedido.fechaPedido).getTime())
      ? new Date(pedido.fechaPedido).toLocaleDateString("es-CO")
      : "Sin fecha";
    const total = `$${Number(pedido.total || 0).toLocaleString("es-CO")}`;

    return esEmpleado
      ? [
          pedido.id,
          cliente,
          pedido.usuario?.email || "No registrado",
          pedido.usuario?.telefono || "No registrado",
          formatearEstadoPedido(pedido.estado),
          fecha,
          [pedido.direccion, pedido.ciudad, pedido.pais].filter(Boolean).join(", ") || "Sin dirección",
          total,
        ]
      : [
          pedido.id,
          cliente,
          pedido.usuario?.email || "No registrado",
          formatearEstadoPedido(pedido.estado),
          fecha,
          pedido.ciudad || "Sin ciudad",
          total,
        ];
  });
  const titulo = "Reporte de pedidos";
  const subtitulo = `Generado: ${new Date().toLocaleString("es-CO")}  ·  ${filas.length} pedidos`;

  addPdfReportHeader(
    documento,
    titulo,
    subtitulo,
    esEmpleado ? "EMPLEADO" : "ADMINISTRACIÓN",
    logoDataUrl,
  );
  autoTable(documento, {
    ...createPdfTableStyles(documento, {
      fontSize: esEmpleado ? 7.5 : 8,
      marginTop: 56,
      continuationTitle: titulo,
      logoDataUrl,
    }),
    startY: 56,
    head: [
      esEmpleado
        ? ["ID", "Cliente", "Email", "Teléfono", "Estado", "Fecha", "Dirección de entrega", "Total"]
        : ["ID", "Cliente", "Email", "Estado", "Fecha", "Ciudad", "Total"],
    ],
    body: filas,
  });
  documento.save(esEmpleado ? "reporte-pedidos-empleado.pdf" : "reporte-pedidos.pdf");
}

export async function descargarReporteUsuarios(usuarios) {
  const logoDataUrl = await loadPdfLogo();
  const documento = new jsPDF({ orientation: "landscape" });
  const filas = usuarios.map((usuario) => {
    const rol = String(usuario.rol || "cliente").toLowerCase();
    return [
      usuario.id,
      `${usuario.nombres || ""} ${usuario.apellidos || ""}`.trim() || "Sin nombre",
      usuario.email || "No registrado",
      usuario.telefono || "No registrado",
      ROLES_USUARIO[rol] || usuario.rol || "Sin rol",
      usuario.activo ? "Activo" : "Inactivo",
    ];
  });

  addPdfReportHeader(
    documento,
    "Reporte de usuarios",
    `Generado: ${new Date().toLocaleString("es-CO")}  ·  ${filas.length} usuarios`,
    "ADMINISTRACIÓN",
    logoDataUrl,
  );
  autoTable(documento, {
    ...createPdfTableStyles(documento, {
      fontSize: 9,
      marginTop: 56,
      continuationTitle: "Reporte de usuarios",
      logoDataUrl,
    }),
    startY: 56,
    head: [["ID", "Nombre", "Email", "Teléfono", "Rol", "Estado"]],
    body: filas,
  });
  documento.save("reporte-usuarios.pdf");
}
