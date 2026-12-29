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
    return {
      node,
      element,
      slots,
      rig: element.querySelector(".rig"),
      canvas: element.querySelector("canvas.puppet"),
      clip: element.matches(".clip") ? element : element.querySelector(":scope > .background"),
    };
  });

  const puppets = new Map();
  let renderer = null;
  let theatre = null;

  const segment = (axis, position) => {
    for (let index = 0; index < axis.length - 1; index += 1) {
      if (position <= axis[index + 1]) {
        const width = axis[index + 1] - axis[index];
        return [index, width > 0 ? Math.max(0, (position - axis[index]) / width) : 0];
      }
    }
    return [axis.length - 1, 0];
  };

  const multiply = (outer, inner) => [
    outer[0] * inner[0] + outer[2] * inner[1],
    outer[1] * inner[0] + outer[3] * inner[1],
    outer[0] * inner[2] + outer[2] * inner[3],
    outer[1] * inner[2] + outer[3] * inner[3],
    outer[0] * inner[4] + outer[2] * inner[5] + outer[4],
    outer[1] * inner[4] + outer[3] * inner[5] + outer[5],
  ];

  const pose = (model, values) => {
    const offsets = model.parts.map((part) => new Float64Array(part.verts.length));
    const opacity = model.parts.map((part) => part.opacity);
    const moves = model.nodes.map(() => ({ "t.x": 0, "t.y": 0, "r.x": 0, "r.y": 0, "r.z": 0 }));
    for (const [name, parameter] of Object.entries(model.params)) {
      const value = name in values ? values[name] : parameter.default;
      const span = parameter.max - parameter.min;
      const position = Math.min(1, Math.max(0, (value - parameter.min) / span));
      const [index, weight] = segment(parameter.axis, position);
      for (const binding of parameter.bindings) {
        const low = binding.values[index];
        const high = weight > 0 ? binding.values[index + 1] : low;
        if (binding.kind === "deform") {
          const target = offsets[binding.target];
          for (let value = 0; value < target.length; value += 1) {
            target[value] += low[value] + (high[value] - low[value]) * weight;
          }
        } else if (binding.kind === "opacity") {
          opacity[binding.target] *= low + (high - low) * weight;
        } else {
          moves[binding.target][binding.kind] += low + (high - low) * weight;
        }
      }
    }
    const worlds = [];
    model.nodes.forEach((node, index) => {
      const move = moves[index];
      const roll = node.rot[2] + move["r.z"];
      const across = Math.cos(node.rot[1] + move["r.y"]) * node.scale[0];
      const down = Math.cos(node.rot[0] + move["r.x"]) * node.scale[1];
      const local = [
        Math.cos(roll) * across,
        Math.sin(roll) * across,
        -Math.sin(roll) * down,
        Math.cos(roll) * down,
        node.trans[0] + move["t.x"],
        node.trans[1] + move["t.y"],
      ];
      worlds.push(node.parent < 0 ? local : multiply(worlds[node.parent], local));
    });
    return { offsets, opacity, worlds };
  };

  const draw = (entry, frame) => {
    const puppet = puppets.get(entry);
    if (!puppet) {
      return;
    }
    const values = {};
    for (const [name, keys] of Object.entries(entry.node.puppet.params)) {
      values[name] = at(keys, frame);
    }
    const { model, stage, meshes, context } = puppet;
    const state = pose(model, values);
    const { width, height } = entry.canvas;
    const across = width / model.units;
    const down = height / model.units;
    meshes.forEach((mesh, index) => {
      const part = model.parts[index];
      const [a, b, c, d, e, f] = state.worlds[part.node];
      const offsets = state.offsets[index];
      const vertices = new Float32Array(part.verts.length);
      for (let value = 0; value < vertices.length; value += 2) {
        const x = part.verts[value] + offsets[value];
        const y = part.verts[value + 1] + offsets[value + 1];
        vertices[value] = (a * x + c * y + e) * across;
        vertices[value + 1] = height + (b * x + d * y + f) * down;
      }
      mesh.vertices = vertices;
      mesh.alpha = state.opacity[index];
    });
    renderer.resize(width, height);
    renderer.render({ container: stage, clear: true, clearColor: [0, 0, 0, 0] });
    context.clearRect(0, 0, width, height);
    context.drawImage(renderer.canvas, 0, 0);
  };

  const footage = async (urls) => {
    const images = urls.map((url) => {
      const image = new Image();
      image.src = url;
      return image;
    });
    await Promise.all(images.map((image) => image.decode()));
    return images;
  };

  let seeks = 0;

  const drawStage = async ({ element, stage }, frame) => {
    if (!theatre) {
      return;
    }
    const seek = seeks;
    const clips = (stage.world?.things ?? []).filter(({ clip }) => clip);
    const pictures = clips.map(
      ({ clip: { folder, frames } }) => `${folder}/${at(frames, frame)}.webp`,
    );
    const images = pictures.length > 0 ? await footage(pictures) : [];
    // Exception: a newer seek may have started while the pictures loaded, and only its own counts.
    if (seek !== seeks) {
      return;
    }
    const values = (tracks) =>
      Object.fromEntries(Object.entries(tracks).map(([name, keys]) => [name, at(keys, frame)]));
    const cast = stage.cast.map(({ model, groups, holds, motion, place, shift, turns, shapes }) => ({
      model,
      groups,
      holds,
      motion: at(motion, frame),
      place: at(place, frame),
      shift: at(shift, frame),
      turns: values(turns),
      shapes: values(shapes),
    }));
    theatre.draw(element, stage, {
      cast: cast.filter(({ motion: [opacity] }) => opacity > 0),
      moved: stage.camera ? at(stage.camera, frame) : [0, 0, 0],
      pictures: images,
    });
  };

  const picture = async (url) => {
    const image = new Image();
    image.src = url;
    await image.decode();
    return PIXI.Texture.from(image);
  };

  const build = async (url) => {
    const model = await (await fetch(url)).json();
    const folder = url.slice(0, url.lastIndexOf("/") + 1);
    const textures = await Promise.all(model.parts.map((part) => picture(folder + part.texture)));
    const stage = new PIXI.Container();
    const meshes = model.parts.map((part, index) => {
      const mesh = new PIXI.MeshSimple({
        texture: textures[index],
        vertices: new Float32Array(part.verts.length),
        uvs: new Float32Array(part.uvs),
        indices: new Uint32Array(part.indices),
      });
      stage.addChild(mesh);
      return mesh;
    });
    return { model, stage, meshes };
  };

  const decoded = async (image) => {
    const source = image.src;
    try {
      await image.decode();
    } catch (error) {
      // Exception: a newer seek that changes the picture aborts this decode, and only its own counts.
      if (image.src === source) {
        throw error;
      }
    }
  };

  let shown = 0;

  const render = (time) => {
    const frame = Math.min(data.frames - 1, Math.max(0, Math.round(time * data.fps)));
    const pending = [];
    shown = time;
    seeks += 1;
    for (const entry of nodes) {
      const { node, element, slots, rig } = entry;
      const [opacity, x, y, scale] = at(node.motion, frame);
      element.style.opacity = String(opacity);
      element.style.visibility = opacity > 0 ? "visible" : "hidden";
      element.style.transform = `translate(-50%, -50%) translate(${x}px, ${y}px) scale(${scale})`;
      for (const [keys, layers] of slots) {
        const part = at(keys, frame);
        for (const layer of layers) {
          layer.hidden = layer.dataset.part !== part;
        }
      }
      if (node.breath) {
        rig.style.transform = `scaleY(${at(node.breath, frame)})`;
      }
      if (node.puppet && opacity > 0) {
        draw(entry, frame);
      }
      if (node.stage && opacity > 0) {
        pending.push(drawStage(entry, frame));
      }
      if (node.stage && opacity === 0) {
        element.width = 0;
      }
      if (node.clip && opacity > 0) {
        const source = `${node.clip.folder}/${at(node.clip.frames, frame)}.webp`;
        if (entry.clip.getAttribute("src") !== source) {
          entry.clip.setAttribute("src", source);
        }
        pending.push(decoded(entry.clip));
      }
    }
    return Promise.all(pending);
  };

  const setupStages = async () => {
    const staged = nodes.filter((entry) => entry.node.stage);
    if (staged.length === 0) {
      return;
    }
    const figures = await import("./figure.js");
    await Promise.all(
      staged.map(async (entry) => {
        const { stage } = entry.node;
        entry.stage = typeof stage === "string" ? await (await fetch(stage)).json() : stage;
      }),
    );
    theatre = await figures.theatre(staged.map(({ stage }) => stage));
  };

  const setupPuppets = async () => {
    const rigged = nodes.filter((entry) => entry.node.puppet);
    if (rigged.length === 0) {
      return;
    }
    renderer = await PIXI.autoDetectRenderer({
      preference: "webgl",
      width: 1,
      height: 1,
      backgroundAlpha: 0,
      antialias: false,
      preserveDrawingBuffer: true,
      resolution: 1,
      autoDensity: false,
    });
    const models = new Map();
    for (const entry of rigged) {
      const url = entry.node.puppet.model;
      if (!models.has(url)) {
        models.set(url, await build(url));
      }
      puppets.set(entry, { ...models.get(url), context: entry.canvas.getContext("2d") });
    }
    for (const entry of rigged) {
      draw(entry, 0);
    }
    const pixel = new Uint8Array(4);
    renderer.gl.readPixels(0, 0, 1, 1, renderer.gl.RGBA, renderer.gl.UNSIGNED_BYTE, pixel);
  };

  const setup = async () => {
    await setupPuppets();
    await setupStages();
    await render(shown);
    theatre?.settle();
  };

  window.__hf = window.__hf ?? {};
  window.__hf.buildReady = window.__hf.buildReady ?? {};
  window.__hf.buildReady.animonio = setup();
  window.addEventListener("hf-seek", (event) => {
    event.detail.waitUntil(render(event.detail.time));
  });
  render(0);
})();
