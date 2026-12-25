import { download } from "@/lib/download";

function renderImage(svg: SVGSVGElement) {
  const clone = svg.cloneNode(true) as SVGSVGElement;
  const originals = svg.querySelectorAll("*");
  // A standalone SVG loses the page stylesheet and inherited axis colors.
  clone.querySelectorAll("*").forEach((element, index) => {
    const style = getComputedStyle(originals[index]);
    for (const key of ["fill", "stroke", "font-size", "font-weight", "text-anchor", "opacity"]) {
      element.setAttribute(key, style.getPropertyValue(key));
    }
  });
  clone.querySelectorAll(".recharts-tooltip-cursor, .recharts-active-dot").forEach((node) => node.remove());
  clone.setAttribute("xmlns", "http://www.w3.org/2000/svg");
  const blob = new Blob([new XMLSerializer().serializeToString(clone)], { type: "image/svg+xml" });
  const image = new Image();
  image.src = URL.createObjectURL(blob);
  return image;
}

export async function downloadChart(figure: HTMLElement, title: string, horizontal: string) {
  const svg = figure.querySelector<SVGSVGElement>("svg.recharts-surface");
  if (!svg || !svg.clientWidth) throw new Error("Chart unavailable");
  const image = renderImage(svg);
  try {
    await image.decode();
    const canvas = document.createElement("canvas");
    const context = canvas.getContext("2d");
    if (!context) throw new Error("Canvas unavailable");
    const width = svg.clientWidth;
    const height = svg.clientHeight;
    const caption = figure.querySelector("p:last-child")?.textContent ?? "";
    canvas.width = (width + 48) * 2;
    canvas.height = (height + 148) * 2;
    context.scale(2, 2);
    context.fillStyle = "white";
    context.fillRect(0, 0, width + 48, height + 148);
    context.fillStyle = "#134e4a";
    context.font = "bold 18px sans-serif";
    context.fillText(title, 24, 34, width);
    context.drawImage(image, 24, 54, width, height);
    context.font = "14px sans-serif";
    context.textAlign = "center";
    context.fillStyle = "#334155";
    context.fillText(horizontal, width / 2 + 24, height + 76, width);
    context.font = "12px sans-serif";
    context.fillText(caption, width / 2 + 24, height + 112, width);
    const png = await new Promise<Blob | null>((resolve) => canvas.toBlob(resolve, "image/png"));
    if (!png) throw new Error("PNG encoding failed");
    download(png, "datalens-chart.png");
  } finally {
    URL.revokeObjectURL(image.src);
  }
}
