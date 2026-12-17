/** Copies each table's column headings onto its cells (data-label) so phones can show rows as labelled cards. */
function label(table: HTMLTableElement) {
  const heads = Array.from(table.tHead?.rows[0]?.cells ?? []).map((c) => c.textContent?.trim() ?? "");
  if (!heads.length) return;
  for (const body of [...Array.from(table.tBodies), ...(table.tFoot ? [table.tFoot] : [])]) {
    for (const row of Array.from(body.rows)) {
      let col = 0;
      for (const cell of Array.from(row.cells)) {
        const text = heads[col] ?? "";
        if (cell.getAttribute("data-label") !== text) {
          if (text) cell.setAttribute("data-label", text); else cell.removeAttribute("data-label");
        }
        col += cell.colSpan || 1;
      }
    }
  }
}

export function labelTableCells() {
  let queued = false;
  const run = () => { queued = false; document.querySelectorAll("table").forEach(label); };
  new MutationObserver(() => {
    if (!queued) { queued = true; requestAnimationFrame(run); }
  }).observe(document.body, { childList: true, subtree: true, characterData: true });
}
