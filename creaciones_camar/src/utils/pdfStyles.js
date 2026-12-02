const PDF_COLORS = {
  forest: [48, 71, 37],
  olive: [80, 109, 47],
  ink: [49, 57, 44],
  muted: [111, 119, 105],
  cream: [249, 248, 243],
  pale: [241, 244, 236],
  line: [225, 229, 218],
  gold: [194, 157, 91],
  white: [255, 255, 255],
};

export function addPdfFooter(doc, pageNumber, label = "CREACIONES CAMAR") {
  const pageWidth = doc.internal.pageSize.getWidth();
  const pageHeight = doc.internal.pageSize.getHeight();

  doc.setDrawColor(...PDF_COLORS.line);
  doc.setLineWidth(0.3);
  doc.line(14, pageHeight - 14, pageWidth - 14, pageHeight - 14);
  doc.setFont("helvetica", "normal");
  doc.setFontSize(7.5);
  doc.setTextColor(...PDF_COLORS.muted);
  doc.text(label, 14, pageHeight - 9);
  doc.text(`Pág. ${pageNumber}`, pageWidth - 14, pageHeight - 9, { align: "right" });
}

export function addPdfContinuationHeader(doc, title) {
  const pageWidth = doc.internal.pageSize.getWidth();

  doc.setFillColor(...PDF_COLORS.forest);
  doc.rect(0, 0, pageWidth, 4, "F");
  doc.setFont("times", "bold");
  doc.setFontSize(12);
  doc.setTextColor(...PDF_COLORS.forest);
  doc.text(title, 14, 14);
  doc.setDrawColor(...PDF_COLORS.line);
  doc.setLineWidth(0.3);
  doc.line(14, 19, pageWidth - 14, 19);
}

export function createPdfTableStyles(doc, { fontSize = 8, marginTop = 24, continuationTitle } = {}) {
  return {
    theme: "grid",
    margin: { top: marginTop, right: 14, bottom: 19, left: 14 },
    styles: {
      font: "helvetica",
      fontSize,
      textColor: PDF_COLORS.ink,
      lineColor: PDF_COLORS.line,
      lineWidth: 0.15,
      cellPadding: 3.2,
      valign: "middle",
    },
    headStyles: {
      fillColor: PDF_COLORS.forest,
      textColor: PDF_COLORS.white,
      font: "times",
      fontStyle: "bold",
      fontSize: fontSize + 0.5,
      lineColor: PDF_COLORS.forest,
    },
    alternateRowStyles: { fillColor: PDF_COLORS.cream },
    willDrawPage: ({ pageNumber }) => {
      if (pageNumber > 1 && continuationTitle) {
        addPdfContinuationHeader(doc, continuationTitle);
      }
    },
    didDrawPage: ({ pageNumber }) => addPdfFooter(doc, pageNumber),
  };
}

export function addPdfReportHeader(doc, title, subtitle, section = "ADMINISTRACIÓN") {
  const pageWidth = doc.internal.pageSize.getWidth();

  doc.setFillColor(...PDF_COLORS.cream);
  doc.rect(0, 0, pageWidth, 38, "F");
  doc.setFillColor(...PDF_COLORS.olive);
  doc.rect(0, 0, 4, 38, "F");
  doc.setFillColor(...PDF_COLORS.gold);
  doc.rect(4, 0, 1, 38, "F");

  doc.setFont("helvetica", "bold");
  doc.setFontSize(8);
  doc.setTextColor(...PDF_COLORS.olive);
  doc.text(`CREACIONES CAMAR  /  ${section}`, 14, 11);

  doc.setFont("times", "bold");
  doc.setFontSize(21);
  doc.setTextColor(...PDF_COLORS.forest);
  doc.text(title, 14, 23);

  doc.setFont("helvetica", "normal");
  doc.setFontSize(8);
  doc.setTextColor(...PDF_COLORS.muted);
  doc.text(subtitle, 14, 32);
}

export function getPdfColors() {
  return PDF_COLORS;
}
