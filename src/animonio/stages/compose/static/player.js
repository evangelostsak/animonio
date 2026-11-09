(() => {
  const data = JSON.parse(document.getElementById("animonio-data").textContent);

  const at = (keys, frame) => {
    let low = 0;
    let high = keys.length - 1;
    while (low < high) {
      const middle = (low + high + 1) >> 1;
      if (keys[middle][0] <= frame) {
        low = middle;
      } else {
        high = middle - 1;
      }
    }
    return keys[low][1];
  };

  const nodes = data.nodes.map((node) => {
    const element = document.getElementById(node.id);
    const layers = [...element.querySelectorAll("[data-slot]")];
    const slots = Object.entries(node.slots ?? {}).map(([slot, keys]) => [
      keys,
      layers.filter((layer) => layer.dataset.slot === slot),
    ]);
    return { node, element, slots, rig: element.querySelector(".rig") };
  });

  const render = (time) => {
    const frame = Math.min(data.frames - 1, Math.max(0, Math.round(time * data.fps)));
    for (const { node, element, slots, rig } of nodes) {
      const [opacity, x, y, scale] = at(node.motion, frame);
      element.style.opacity = String(opacity);
      element.style.visibility = opacity > 0 ? "visible" : "hidden";
      element.style.transform = `translate(-50%, -50%) translate(${x}px, ${y}px) scale(${scale})`;
      for (const [keys, layers] of slots) {
        const shown = at(keys, frame);
        for (const layer of layers) {
          layer.hidden = layer.dataset.part !== shown;
        }
      }
      if (node.breath) {
        rig.style.transform = `scaleY(${at(node.breath, frame)})`;
      }
    }
  };

  window.addEventListener("hf-seek", (event) => render(event.detail.time));
  render(0);
})();
