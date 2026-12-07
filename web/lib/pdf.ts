/**
 * PDF exports made in the browser (stack: jsPDF + jspdf-autotable, 00-overview §4): a titled table, A4, with the time it
 * was made and page numbers. Loaded only when someone downloads, so pages stay light.
 */

import { formatDateTime } from "./format";

export type PdfTable = {
  title: string;
  /** Lines under the title: event, date, place, counts. */
  details: string[];
  head: string[];
  body: (string | number)[][];
  fileName: string;
  landscape?: boolean;
  /** A line above the signature space, e.g. "Taken by". */
  signature?: string;
};

export async function downloadTablePdf(table: PdfTable) {
  const [{ jsPDF }, { default: autoTable }] = await Promise.all([import("jspdf"), import("jspdf-autotable")]);
  const doc = new jsPDF({ orientation: table.landscape ? "landscape" : "portrait", unit: "pt", format: "a4" });
  const width = doc.internal.pageSize.getWidth();
  doc.setFont("helvetica", "bold");
  doc.setFontSize(9);
  doc.setTextColor(200, 80, 20);
  doc.text("KIET DEEMED TO BE UNIVERSITY · KIET PROJECTS", 40, 40);
  doc.setTextColor(15, 23, 42);
  doc.setFontSize(16);
  doc.text(table.title, 40, 62, { maxWidth: width - 80 });
  doc.setFont("helvetica", "normal");
  doc.setFontSize(10);
  let y = 82;
  for (const line of table.details) {
    doc.text(line, 40, y, { maxWidth: width - 80 });
    y += 14;
  }
  autoTable(doc, {
    startY: y + 6,
    head: [table.head],
    body: table.body.map((row) => row.map((cell) => String(cell))),
    styles: { fontSize: 9, cellPadding: 5, lineColor: [226, 232, 240], lineWidth: 0.5 },
    headStyles: { fillColor: [15, 23, 42], textColor: 255, fontStyle: "bold" },
    alternateRowStyles: { fillColor: [248, 250, 252] },
    margin: { left: 40, right: 40, bottom: 50 },
  });
  if (table.signature) {
    // After the table; on a new page if the last one has no room left.
    const end = (doc as unknown as { lastAutoTable?: { finalY: number } }).lastAutoTable?.finalY ?? y;
    let lineY = end + 60;
    if (lineY > doc.internal.pageSize.getHeight() - 70) {
      doc.addPage();
      lineY = 100;
    }
    doc.setTextColor(15, 23, 42);
    doc.setFontSize(10);
    doc.line(width - 220, lineY, width - 40, lineY);
    doc.text(table.signature, width - 220, lineY + 14);
  }
  const pages = doc.getNumberOfPages();
  const made = `Downloaded ${formatDateTime(new Date().toISOString())} (IST)`;
  for (let page = 1; page <= pages; page += 1) {
    doc.setPage(page);
    doc.setFontSize(8);
    doc.setTextColor(100, 116, 139);
    const bottom = doc.internal.pageSize.getHeight() - 24;
    doc.text(made, 40, bottom);
    doc.text(`Page ${page} of ${pages}`, width - 40, bottom, { align: "right" });
  }
  doc.save(table.fileName);
}

/** A file name from a title: "Mid-term review" → "Mid-term-review-attendance.pdf". */
export function pdfName(title: string, what: string): string {
  return `${title.replace(/[^\w-]+/g, "-").replace(/-+/g, "-").slice(0, 60) || "event"}-${what}.pdf`;
}
