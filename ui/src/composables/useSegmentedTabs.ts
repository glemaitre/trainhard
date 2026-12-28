/**
 * ArrowLeft/ArrowRight roving for a `.segmented[role="tablist"]` group:
 * moves focus to the neighbouring enabled button and activates it.
 */
export function onSegmentedKeydown(event: KeyboardEvent): void {
  if (event.key !== "ArrowLeft" && event.key !== "ArrowRight") return;
  const group = event.currentTarget as HTMLElement | null;
  if (!group) return;
  const buttons = Array.from(
    group.querySelectorAll<HTMLButtonElement>(
      'button[role="tab"]:not(:disabled), .segmented-btn:not(:disabled)'
    )
  );
  const current = buttons.indexOf(document.activeElement as HTMLButtonElement);
  if (current === -1 || buttons.length === 0) return;
  event.preventDefault();
  const step = event.key === "ArrowRight" ? 1 : -1;
  const next = buttons[(current + step + buttons.length) % buttons.length];
  next.focus();
  next.click();
}
