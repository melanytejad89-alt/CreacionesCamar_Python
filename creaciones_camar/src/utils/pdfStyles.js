const PDF_COLORS = {
  forest: [48, 71, 37],
  olive: [80, 109, 47],
  ink: [49, 57, 44],
  muted: [111, 119, 105],
  cream: [249, 248, 243],
  pale: [241, 244, 236],
  line: [225, 229, 218],
  gold: [194, 157, 91],
  warmGold: [224, 197, 145],
  white: [255, 255, 255],
};

export function addPdfFooter(doc, pageNumber, label = "CREACIONES CAMAR") {
  const pageWidth = doc.internal.pageSize.getWidth();
  const pageHeight = doc.internal.pageSize.getHeight();

  doc.setFillColor(...PDF_COLORS.forest);
  doc.rect(0, pageHeight - 5, pageWidth, 5, "F");
  doc.setDrawColor(...PDF_COLORS.line);
  doc.setLineWidth(0.3);
  doc.line(14, pageHeight - 14, pageWidth - 14, pageHeight - 14);
  doc.setFont("helvetica", "bold");
  doc.setFontSize(7);
  doc.setTextColor(...PDF_COLORS.muted);
  doc.text(label, 14, pageHeight - 9);
  doc.setFont("helvetica", "normal");
  doc.text(`Página ${pageNumber}`, pageWidth - 14, pageHeight - 9, { align: "right" });
}

export async function loadPdfLogo() {
  try {
    const response = await fetch("/logo.png");
    if (!response.ok) return null;
    const blob = await response.blob();
    return await new Promise((resolve) => {
      const reader = new FileReader();
      reader.onload = () => resolve(String(reader.result || ""));
      reader.onerror = () => resolve(null);
      reader.readAsDataURL(blob);
    });
  } catch {
    return null;
  }
}

export function addPdfLogo(doc, logoDataUrl, x, y, size) {
  if (!logoDataUrl) return;
  try {
    doc.addImage(logoDataUrl, "PNG", x, y, size, size, undefined, "FAST");
  } catch {
    // The PDF remains usable if the logo cannot be embedded.
  }
}

export function addPdfContinuationHeader(doc, title, logoDataUrl = null) {
  const pageWidth = doc.internal.pageSize.getWidth();

  doc.setFillColor(...PDF_COLORS.forest);
  doc.rect(0, 0, pageWidth, 22, "F");
  doc.setFillColor(...PDF_COLORS.gold);
  doc.rect(0, 0, 4, 22, "F");
  doc.setFont("times", "italic");
  doc.setFontSize(12);
  doc.setTextColor(...PDF_COLORS.white);
  doc.text(title, 14, 13);
  doc.setDrawColor(...PDF_COLORS.line);
  doc.setLineWidth(0.3);
  doc.line(14, 26, pageWidth - 14, 26);
  addPdfLogo(doc, logoDataUrl, pageWidth - 29, 4, 14);
}

export function createPdfTableStyles(doc, { fontSize = 8, marginTop = 24, continuationTitle, logoDataUrl = null } = {}) {
  return {
    theme: "grid",
    margin: { top: marginTop, right: 14, bottom: 19, left: 14 },
    styles: {
      font: "helvetica",
      fontSize,
      textColor: PDF_COLORS.ink,
      lineColor: PDF_COLORS.line,
      lineWidth: 0.15,
      cellPadding: 2.8,
      valign: "middle",
    },
    headStyles: {
      fillColor: PDF_COLORS.forest,
      textColor: PDF_COLORS.white,
      font: "helvetica",
      fontStyle: "bold",
      fontSize: fontSize + 0.5,
      lineColor: PDF_COLORS.forest,
      halign: "left",
    },
    alternateRowStyles: { fillColor: PDF_COLORS.cream },
    willDrawPage: ({ pageNumber }) => {
      if (pageNumber > 1 && continuationTitle) {
        addPdfContinuationHeader(doc, continuationTitle, logoDataUrl);
      }
    },
    didDrawPage: ({ pageNumber }) => addPdfFooter(doc, pageNumber),
  };
}

export function addPdfReportHeader(doc, title, subtitle, section = "ADMINISTRACIÓN", logoDataUrl = null) {
  const pageWidth = doc.internal.pageSize.getWidth();

  doc.setFillColor(...PDF_COLORS.cream);
  doc.rect(0, 0, pageWidth, 50, "F");
  doc.setFillColor(...PDF_COLORS.forest);
  doc.rect(0, 0, 5, 50, "F");
  doc.setFillColor(...PDF_COLORS.gold);
  doc.rect(5, 0, 1.5, 50, "F");

  doc.setFont("helvetica", "bold");
  doc.setFontSize(7.5);
  doc.setTextColor(...PDF_COLORS.olive);
  doc.text(`CREACIONES CAMAR`, 14, 11);
  doc.setFontSize(7);
  doc.setTextColor(...PDF_COLORS.gold);
  doc.text(section, 14, 17);

  doc.setFont("times", "italic");
  doc.setFontSize(22);
  doc.setTextColor(...PDF_COLORS.forest);
  doc.text(title, 14, 29);

  doc.setFont("helvetica", "normal");
  doc.setFontSize(7.5);
  doc.setTextColor(...PDF_COLORS.muted);
  doc.text(subtitle, 14, 40);
  doc.setFillColor(...PDF_COLORS.pale);
  doc.roundedRect(pageWidth - 49, 8, 35, 35, 4, 4, "F");
  addPdfLogo(doc, logoDataUrl, pageWidth - 47, 9, 31);
}

export function getPdfColors() {
  return PDF_COLORS;
}
