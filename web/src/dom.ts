/**
 * Safe DOM & HTML escaping utilities (Wave 0 XSS hardening).
 */

const HTML_ESCAPE_MAP: Record<string, string> = {
  "&": "&amp;",
  "<": "&lt;",
  ">": "&gt;",
  '"': "&quot;",
  "'": "&#39;",
};

export function escapeHtml(value: unknown): string {
  return String(value ?? "").replace(/[&<>"']/g, (ch) => HTML_ESCAPE_MAP[ch] || ch);
}

/** Allow only safe image URL schemes (data:, blob:, https:, http:, or relative paths). */
export function safeImageUrl(url: string | undefined | null): string {
  if (!url) return "";
  const trimmed = url.trim();
  if (/^(data:image\/|blob:|https?:\/\/|\/|\.\/|\.\.\/)/i.test(trimmed)) {
    return escapeHtml(trimmed);
  }
  return "";
}

/** Populate a summary element safely with bold title + secondary meta text (no innerHTML). */
export function setFileSummary(el: HTMLElement, fileName: string, metaText: string): void {
  const strong = document.createElement("strong");
  strong.textContent = fileName;
  const span = document.createElement("span");
  span.textContent = metaText;
  el.replaceChildren(strong, span);
}
