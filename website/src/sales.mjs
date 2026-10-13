// Compile marked sales links into inert buttons; no client-side handler is needed.
export function gateSales(html, salesOpen) {
  return html.replace(/<a\b([^>]*\bdata-sales-cta\b[^>]*)>([\s\S]*?)<\/a>/g, (_, attributes, label) => {
    if (salesOpen) return `<a${attributes}>${label}</a>`;
    const buttonAttributes = attributes.replace(/\s+href="[^"]*"/, '');
    return `<button type="button" aria-disabled="true" title="Coming soon"${buttonAttributes}>${label}</button>`;
  });
}
