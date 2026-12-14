import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { jsPDF } from "jspdf";
import autoTable from "jspdf-autotable";
import "../../styles/style_cliente.css";
import { apiFetch } from "../../utils/api";
import {
  addPdfContinuationHeader,
  addPdfFooter,
  addPdfLogo,
  createPdfTableStyles,
  getPdfColors,
  loadPdfLogo,
} from "../../utils/pdfStyles";

function normalizarEstado(estado) {
  if (!estado) return "pendiente";
  const valor = String(estado).trim().toLowerCase();
  if (valor === "cancelado" || valor === "cancelada") return "cancelado";
  if (valor === "en camino" || valor === "enviado" || valor === "confirmado") return "enviado";
  if (valor === "entregado") return "entregado";
  if (valor === "pendiente" || valor === "en proceso") return "pendiente";
  return "pendiente";
}

function obtenerClaseEstado(estado) {
  const estadoNormalizado = normalizarEstado(estado);
  return estadoNormalizado === "enviado" ? "enviado" : estadoNormalizado === "entregado" ? "entregado" : estadoNormalizado === "cancelado" ? "cancelado" : "pendiente";
}

function formatearFecha(fechaTexto) {
  if (!fechaTexto) return "Sin fecha";
  const fecha = new Date(fechaTexto);
  if (Number.isNaN(fecha.getTime())) return "Sin fecha";
  return fecha.toLocaleDateString("es-CO", { day: "numeric", month: "long", year: "numeric" });
}

const MONEDAS_PAIS = {
  Argentina: { moneda: "ARS", locale: "es-AR", tasaCop: 0.29 },
  Bolivia: { moneda: "BOB", locale: "es-BO", tasaCop: 0.0025 },
  Brasil: { moneda: "BRL", locale: "pt-BR", tasaCop: 0.0013 },
  Chile: { moneda: "CLP", locale: "es-CL", tasaCop: 0.23 },
  Colombia: { moneda: "COP", locale: "es-CO", tasaCop: 1 },
  Ecuador: { moneda: "USD", locale: "es-EC", tasaCop: 0.00025 },
  Paraguay: { moneda: "PYG", locale: "es-PY", tasaCop: 1.85 },
  Perú: { moneda: "PEN", locale: "es-PE", tasaCop: 0.00094 },
  Uruguay: { moneda: "UYU", locale: "es-UY", tasaCop: 0.010 },
  México: { moneda: "MXN", locale: "es-MX", tasaCop: 0.0043 },
};

function obtenerMoneda(pais) {
  return MONEDAS_PAIS[pais] || MONEDAS_PAIS.Colombia;
}

function formatearPrecio(precio, pais = "Colombia") {
  const configuracion = obtenerMoneda(pais);
  const valor = Number(precio || 0) * configuracion.tasaCop;
  return new Intl.NumberFormat(configuracion.locale, {
    style: "currency",
    currency: configuracion.moneda,
    maximumFractionDigits: ["COP", "CLP", "PYG"].includes(configuracion.moneda) ? 0 : 2,
  }).format(valor);
}

function obtenerImagenProducto(imagen) {
  if (!imagen) return "";
  if (imagen.startsWith("http")) return imagen;
  return `http://localhost:8080${imagen.startsWith("/") ? imagen : `/${imagen}`}`;
}

function obtenerDetalles(pedido) {
  return pedido.detalles || pedido.items || [];
}

function obtenerPrecioDetalle(detalle) {
  return Number(detalle.producto?.precio || detalle.precioUnitario || 0);
}

function formatearFechaCompleta(fechaTexto) {
  if (!fechaTexto) return "Sin fecha";
  const fecha = new Date(fechaTexto);
  if (Number.isNaN(fecha.getTime())) return "Sin fecha";
  return fecha.toLocaleString("es-CO", {
    day: "numeric",
    month: "long",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

async function descargarRecibo(pedido) {
  const logoDataUrl = await loadPdfLogo();
  const doc = new jsPDF();
  const colors = getPdfColors();
  const detalles = obtenerDetalles(pedido);
  const pais = pedido.pais || "Colombia";
  const moneda = obtenerMoneda(pais).moneda;
  const total = Number(pedido.total || 0);
  const subtotal = Math.max(0, total - 12000);
  const numeroPedido = pedido.codigo || pedido.id;
  const filas = detalles.map((detalle) => [
    detalle.producto?.nombre || "Producto",
    detalle.talla || "Única",
    String(Number(detalle.cantidad || 0)),
    formatearPrecio(obtenerPrecioDetalle(detalle), pais),
    formatearPrecio(obtenerPrecioDetalle(detalle) * Number(detalle.cantidad || 0), pais),
  ]);

  doc.setFillColor(...colors.forest);
  doc.rect(0, 0, 210, 42, "F");
  doc.setFillColor(...colors.gold);
  doc.rect(0, 0, 4, 42, "F");
  doc.setFillColor(...colors.pale);
  doc.roundedRect(12, 7, 32, 32, 4, 4, "F");
  addPdfLogo(doc, logoDataUrl, 16, 11, 24);
  doc.setTextColor(...colors.white);
  doc.setFontSize(7.5);
  doc.setFont("helvetica", "bold");
  doc.text("CREACIONES CAMAR", 50, 12);
  doc.setFontSize(20);
  doc.setFont("times", "italic");
  doc.text("Recibo de compra", 50, 24);
  doc.setFontSize(7);
  doc.setFont("helvetica", "normal");
  doc.text("ENTREGAS NACIONALES E INTERNACIONALES", 50, 32);
  doc.setFontSize(7.5);
  doc.setFont("helvetica", "bold");
  doc.text(`PEDIDO #${numeroPedido}`, 194, 12, { align: "right" });
  doc.setFont("helvetica", "normal");
  doc.text(formatearFechaCompleta(pedido.fechaPedido || pedido.created_at || pedido.fecha_pedido), 194, 20, { align: "right" });
  doc.setFillColor(...colors.olive);
  doc.roundedRect(143, 27, 51, 8, 4, 4, "F");
  doc.setFont("helvetica", "bold");
  doc.setFontSize(7);
  doc.text(String(pedido.estado || "pendiente").toUpperCase(), 168.5, 32.5, { align: "center" });

  doc.setTextColor(...colors.forest);
  doc.setFontSize(14);
  doc.setFont("times", "bold");
  doc.text("Detalle del pedido", 16, 51);
  autoTable(doc, {
    ...createPdfTableStyles(doc, { fontSize: 9, marginTop: 45, continuationTitle: `Recibo · Pedido #${numeroPedido}`, logoDataUrl }),
    startY: 57,
    head: [["Producto", "Talla", "Cantidad", "Precio unitario", "Total"]],
    body: filas.length ? filas : [["Sin detalles", "-", "-", "-", "-"]],
  });

  doc.setFont("helvetica", "normal");
  doc.setFontSize(8);
  const datosRecibo = [
    ["Estado", pedido.estado || "pendiente"],
    ["Moneda", `${moneda} (${pais})`],
    ["Método de pago", pedido.metodoPago?.nombre || pedido.metodoPagoNombre || "No especificado"],
    ["Entrega", [pedido.direccion, pedido.ciudad, pedido.pais].filter(Boolean).join(", ") || "No especificada"],
  ].map(([etiqueta, valor]) => ({
    etiqueta,
    lineas: doc.splitTextToSize(String(valor), 88),
  }));
  const altoDatos = datosRecibo.reduce((alto, dato) => alto + 8 + dato.lineas.length * 3.5, 0) + 4;
  let resumenY = (doc.lastAutoTable?.finalY || 65) + 9;
  const pageHeight = doc.internal.pageSize.getHeight();
  if (resumenY + Math.max(55, altoDatos) > pageHeight - 18) {
    doc.addPage();
    addPdfContinuationHeader(doc, `Recibo · Pedido #${numeroPedido}`, logoDataUrl);
    resumenY = 31;
  }

  const pageWidth = doc.internal.pageSize.getWidth();
  const cardX = pageWidth - 94;
  const cardWidth = 78;
  doc.setFillColor(...colors.pale);
  doc.roundedRect(cardX, resumenY, cardWidth, 46, 3, 3, "F");
  doc.setFont("helvetica", "normal");
  doc.setFontSize(8);
  doc.setTextColor(...colors.muted);
  doc.text("Subtotal", cardX + 6, resumenY + 10);
  doc.text("Envío", cardX + 6, resumenY + 19);
  doc.setDrawColor(...colors.line);
  doc.line(cardX + 6, resumenY + 24, cardX + cardWidth - 6, resumenY + 24);
  doc.setFont("helvetica", "bold");
  doc.setFontSize(8);
  doc.setTextColor(...colors.ink);
  doc.text(formatearPrecio(subtotal, pais), cardX + cardWidth - 6, resumenY + 10, { align: "right" });
  doc.text(formatearPrecio(12000, pais), cardX + cardWidth - 6, resumenY + 19, { align: "right" });
  doc.setFontSize(9);
  doc.setTextColor(...colors.forest);
  doc.text("TOTAL", cardX + 6, resumenY + 36);
  doc.setFontSize(12);
  doc.setFont("times", "bold");
  doc.text(formatearPrecio(total, pais), cardX + cardWidth - 6, resumenY + 36, { align: "right" });

  const datosX = 16;
  let datosY = resumenY + 4;
  datosRecibo.forEach(({ etiqueta, lineas }) => {
    doc.setFont("helvetica", "bold");
    doc.setFontSize(7);
    doc.setTextColor(...colors.olive);
    doc.text(etiqueta.toUpperCase(), datosX, datosY);
    doc.setFont("helvetica", "normal");
    doc.setFontSize(8);
    doc.setTextColor(...colors.ink);
    doc.text(lineas, datosX, datosY + 4);
    datosY += 8 + lineas.length * 3.5;
  });
  doc.setFont("times", "italic");
  doc.setFontSize(9);
  doc.setTextColor(...colors.muted);
  doc.text("Gracias por comprar en Creaciones Camar.", 16, datosY + 2);
  for (let pageNumber = 1; pageNumber <= doc.internal.getNumberOfPages(); pageNumber += 1) {
    doc.setPage(pageNumber);
    addPdfFooter(doc, pageNumber, "RECIBO DE COMPRA");
  }
  doc.save(`recibo-pedido-${numeroPedido}.pdf`);
}

export default function Pedidos() {
  const [pedidos, setPedidos] = useState([]);
  const [cargando, setCargando] = useState(true);
  const [error, setError] = useState("");
  const [cancelandoId, setCancelandoId] = useState(null);
  const [pedidoPorCancelar, setPedidoPorCancelar] = useState(null);
  const [pedidoDetalleId, setPedidoDetalleId] = useState(null);
  const [pedidoRecibo, setPedidoRecibo] = useState(null);

  useEffect(() => {
    const usuarioGuardado = JSON.parse(localStorage.getItem("user") || localStorage.getItem("usuario") || "{}") || {};
    if (!usuarioGuardado.id) {
      setCargando(false);
      setError("Debes iniciar sesión para ver tus pedidos.");
      return;
    }

    apiFetch(`/api/pedidos/usuario/${usuarioGuardado.id}`)
      .then((lista) => setPedidos(Array.isArray(lista) ? lista : []))
      .catch((err) => setError(err.message || "No se pudieron cargar los pedidos."))
      .finally(() => setCargando(false));
  }, []);

  async function cancelarPedido() {
    const pedido = pedidoPorCancelar;
    if (!pedido) return;
    const usuarioGuardado = JSON.parse(localStorage.getItem("user") || localStorage.getItem("usuario") || "{}") || {};
    setCancelandoId(pedido.id);
    setError("");
    try {
      const pedidoCancelado = await apiFetch(`/api/pedidos/${pedido.id}/cancelar`, {
        method: "PUT",
      });
      setPedidos((anteriores) => anteriores.map((anterior) => anterior.id === pedido.id ? pedidoCancelado : anterior));
      setPedidoPorCancelar(null);
    } catch (err) {
      setError(err.message || "No se pudo cancelar el pedido.");
    } finally {
      setCancelandoId(null);
    }
  }

  return (
    <div className="pedidos-container">
      <h2 className="section-title" style={{ marginBottom: 24 }}>Mis pedidos</h2>

      {cargando && <p className="text-muted">Cargando pedidos...</p>}
      {error && <div className="alert alert-danger">{error}</div>}

      {!cargando && !error && pedidos.length === 0 ? (
        <div className="text-center text-muted py-5">
          <i className="bi bi-bag-x fs-2 d-block mb-2"></i>
          Aún no tienes pedidos.
          <br />
          <Link to="/cliente/catalogo" className="btn btn-main mt-3">Ir al catálogo</Link>
        </div>
      ) : (
        pedidos.map((pedido) => {
          const detallePedido = obtenerDetalles(pedido);
          const estado = pedido.estado || "pendiente";
          const puedeCancelar = ["pendiente", "confirmado"].includes(String(estado).trim().toLowerCase());
          const mostrarDetalles = pedidoDetalleId === pedido.id;
          const fecha = pedido.fechaPedido || pedido.created_at || pedido.fecha_pedido;
          const total = Number(pedido.total || 0);
          const pais = pedido.pais || "Colombia";

          return (
            <div key={pedido.id} className="pedido-card">
              <div className="pedido-header">
                <div>
                  <p className="pedido-id">Pedido {pedido.codigo || pedido.id}</p>
                  <p className="pedido-fecha">{formatearFecha(fecha)}</p>
                </div>
                <div className="pedido-header-actions">
                  <span className={`pedido-estado ${obtenerClaseEstado(estado)}`}>{estado}</span>
                  <button
                    type="button"
                    className="pedido-detalle-btn"
                    onClick={() => setPedidoDetalleId(mostrarDetalles ? null : pedido.id)}
                    aria-expanded={mostrarDetalles}
                  >
                    <i className={`bi ${mostrarDetalles ? "bi-chevron-up" : "bi-chevron-down"}`} aria-hidden="true"></i>
                    {mostrarDetalles ? "Ocultar detalles" : "Ver detalles"}
                  </button>
                </div>
              </div>

              {mostrarDetalles && <div className="pedido-items pedido-items--details">
                {detallePedido.length === 0 ? (
                  <div className="pedido-item-row">
                    <span>Sin detalles de pedido</span>
                  </div>
                ) : (
                  detallePedido.map((item, index) => {
                    const producto = item.producto || item.productoDetalle || {};
                    const cantidad = Number(item.cantidad || 0);
                    const precio = Number(producto.precio || item.precioUnitario || 0);
                    const talla = item.talla || "Única";
                    const nombreProducto = producto.nombre || "Producto";
                    const descripcion = producto.descripcionCorta || producto.descripcion_corta || producto.descripcion || "Prenda seleccionada de nuestra colección.";
                    const categoria = producto.categoria?.tipoCategoria || producto.categoria || "Colección Camar";
                    const imagen = obtenerImagenProducto(producto.imagen);

                    return (
                      <div key={`${pedido.id}-${index}`} className="pedido-item-detail">
                        <div className="pedido-item-detail__image">
                          {imagen ? <img src={imagen} alt={nombreProducto} /> : <i className="bi bi-image" aria-hidden="true"></i>}
                        </div>
                        <div className="pedido-item-detail__info">
                          <div className="pedido-item-detail__topline">
                            <div>
                              <h4>{nombreProducto}</h4>
                              <p>{categoria}</p>
                            </div>
                            <strong>{formatearPrecio(precio * cantidad, pais)}</strong>
                          </div>
                          <p className="pedido-item-detail__description">{descripcion}</p>
                          <div className="pedido-item-detail__meta">
                            <span><b>Talla</b> {talla}</span>
                            <span><b>Cantidad</b> {cantidad}</span>
                            <span><b>Precio unitario</b> {formatearPrecio(precio, pais)}</span>
                          </div>
                        </div>
                      </div>
                    );
                  })
                )}
              </div>}

              <div className="pedido-footer">
                <div className="pedido-footer-summary">
                  <div className="pedido-total">
                    <span className="pedido-total-label">Total del pedido</span>
                    <span className="pedido-total-val">{formatearPrecio(total, pais)}</span>
                  </div>
                  <button type="button" className="pedido-recibo-btn" onClick={() => setPedidoRecibo(pedido)}>
                    <i className="bi bi-receipt" aria-hidden="true"></i>
                    Ver recibo
                  </button>
                </div>
                {puedeCancelar && (
                  <button
                    type="button"
                    className="pedido-cancelar-btn"
                    onClick={() => setPedidoPorCancelar(pedido)}
                    disabled={cancelandoId === pedido.id}
                  >
                    <i className="bi bi-x-circle" aria-hidden="true"></i>
                    <span>{cancelandoId === pedido.id ? "Cancelando..." : "Cancelar pedido"}</span>
                  </button>
                )}
              </div>
            </div>
          );
        })
      )}

      {pedidoPorCancelar && (
        <div className="pedido-cancelar-overlay" role="presentation" onMouseDown={(event) => event.target === event.currentTarget && setPedidoPorCancelar(null)}>
          <section className="pedido-cancelar-modal" role="dialog" aria-modal="true" aria-labelledby="cancelar-pedido-titulo">
            <button type="button" className="pedido-cancelar-close" onClick={() => setPedidoPorCancelar(null)} aria-label="Cerrar confirmación">×</button>
            <div className="pedido-cancelar-icon" aria-hidden="true"><i className="bi bi-exclamation-lg"></i></div>
            <p className="pedido-cancelar-eyebrow">Confirmar acción</p>
            <h3 id="cancelar-pedido-titulo">¿Cancelar este pedido?</h3>
            <p className="pedido-cancelar-copy">El pedido {pedidoPorCancelar.codigo || `#${pedidoPorCancelar.id}`} se cancelará y sus productos volverán a estar disponibles.</p>
            <div className="pedido-cancelar-actions">
              <button type="button" className="pedido-cancelar-no" onClick={() => setPedidoPorCancelar(null)}>Volver</button>
              <button type="button" className="pedido-cancelar-yes" onClick={cancelarPedido} disabled={cancelandoId === pedidoPorCancelar.id}>
                <i className="bi bi-x-circle" aria-hidden="true"></i>
                {cancelandoId === pedidoPorCancelar.id ? "Cancelando..." : "Sí, cancelar pedido"}
              </button>
            </div>
          </section>
        </div>
      )}

      {pedidoRecibo && (
        <div className="pedido-recibo-overlay" role="presentation" onMouseDown={(event) => event.target === event.currentTarget && setPedidoRecibo(null)}>
          <section className="pedido-recibo-modal" role="dialog" aria-modal="true" aria-labelledby="recibo-pedido-titulo">
            <button type="button" className="pedido-recibo-close" onClick={() => setPedidoRecibo(null)} aria-label="Cerrar recibo">×</button>
            <div className="pedido-recibo-heading">
              <div className="pedido-recibo-brand"><i className="bi bi-bag-heart" aria-hidden="true"></i> CAMAR</div>
              <span>Recibo de compra</span>
            </div>
            <div className="pedido-recibo-number">
              <div><small>Pedido</small><strong id="recibo-pedido-titulo">#{pedidoRecibo.codigo || pedidoRecibo.id}</strong></div>
              <div><small>Fecha</small><strong>{formatearFechaCompleta(pedidoRecibo.fechaPedido || pedidoRecibo.created_at || pedidoRecibo.fecha_pedido)}</strong></div>
              <span className={`pedido-estado ${obtenerClaseEstado(pedidoRecibo.estado)}`}>{pedidoRecibo.estado || "pendiente"}</span>
            </div>

            <div className="pedido-recibo-info">
              <div><small>Entrega</small><strong>{[pedidoRecibo.direccion, pedidoRecibo.ciudad, pedidoRecibo.pais].filter(Boolean).join(", ") || "No especificada"}</strong></div>
              <div><small>Moneda</small><strong>{obtenerMoneda(pedidoRecibo.pais).moneda} ({pedidoRecibo.pais || "Colombia"})</strong></div>
              <div><small>Método de pago</small><strong>{pedidoRecibo.metodoPago?.nombre || pedidoRecibo.metodoPagoNombre || "No especificado"}</strong></div>
            </div>

            <div className="pedido-recibo-products">
              {obtenerDetalles(pedidoRecibo).map((detalle, index) => {
                const cantidad = Number(detalle.cantidad || 0);
                const precio = obtenerPrecioDetalle(detalle);
                return (
                  <div className="pedido-recibo-product" key={`${pedidoRecibo.id}-recibo-${index}`}>
                    <div><strong>{detalle.producto?.nombre || "Producto"}</strong><small>Talla {detalle.talla || "Única"} · Cantidad {cantidad}</small></div>
                    <span>{formatearPrecio(precio * cantidad, pedidoRecibo.pais)}</span>
                  </div>
                );
              })}
            </div>

            <div className="pedido-recibo-totals">
              <div><span>Subtotal</span><span>{formatearPrecio(Math.max(0, Number(pedidoRecibo.total || 0) - 12000), pedidoRecibo.pais)}</span></div>
              <div><span>Envío</span><span>{formatearPrecio(12000, pedidoRecibo.pais)}</span></div>
              <div className="pedido-recibo-total"><strong>Total</strong><strong>{formatearPrecio(Number(pedidoRecibo.total || 0), pedidoRecibo.pais)}</strong></div>
            </div>
            <button type="button" className="pedido-recibo-download" onClick={() => descargarRecibo(pedidoRecibo)}>
              <i className="bi bi-file-earmark-pdf" aria-hidden="true"></i>
              Descargar recibo en PDF
            </button>
          </section>
        </div>
      )}
    </div>
  );
}
