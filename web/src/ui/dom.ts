export type Command = (
  name: string,
  args?: Record<string, unknown>,
) => Promise<unknown>;

export function element<K extends keyof HTMLElementTagNameMap>(
  tag: K,
  className = "",
  text?: string,
): HTMLElementTagNameMap[K] {
  const node = document.createElement(tag);
  node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

export function button(
  label: string,
  action: () => void,
  className = "cat-button",
): HTMLButtonElement {
  const node = element("button", className, label);
  node.type = "button";
  node.addEventListener("click", action);
  return node;
}

export function paragraph(text: string, className = ""): HTMLParagraphElement {
  return element("p", className, text);
}

export function titled(title: string, ...children: HTMLElement[]): HTMLElement {
  const section = element("section", "cat-section");
  section.append(element("h3", "", title), ...children);
  return section;
}
