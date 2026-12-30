import * as THREE from "three";
import { outline, paint, toonSteps, unlined } from "./paint.js";
import { GLTFLoader } from "./three/gltf-loader.js";
import { OutlineEffect } from "./three/outline-effect.js";
import { clone } from "./three/skeleton-utils.js";
import { prepared, surroundings } from "./world.js";

const LENGTH = new THREE.Vector3(0, 1, 0);
const LIGHT = {
  sunward: new THREE.Vector3(1.1, 2.4, 1.9).normalize().toArray(),
  colour: "#fff4e0",
  strength: 2,
  sky: "#ffffff",
  bounce: "#e6d2bc",
  fill: 2,
};
const SUN_HEIGHT = 4;
const TALLEST = 1.1;
const SMALL = { reach: 1.6, pixels: 2048 };
const LARGE_PIXELS = 4096;
const FINE = 2.6 / SMALL.pixels;
const LINE = 0.0022;
const MILLIMETRES = 1000;
const FAR = 50;
const FARTHEST = 120;
const NEAREST = 0.05;

const sunlight = () => {
  const sun = new THREE.DirectionalLight();
  sun.castShadow = true;
  return sun;
};

const shine = (sun, around, light, [x, z, reach]) => {
  const { shadow, target, position } = sun;
  const [, high] = light.sunward;
  const pixels = reach > SMALL.reach ? LARGE_PIXELS : SMALL.pixels;
  if (shadow.mapSize.x !== pixels) {
    shadow.map?.dispose();
    shadow.map = null;
    shadow.mapSize.set(pixels, pixels);
  }
  const coarse = (2 * reach) / pixels / FINE;
  const away = reach + SUN_HEIGHT;
  target.position.set(x, 0, z);
  position.set(...light.sunward).multiplyScalar(away).add(target.position);
  sun.color.set(light.colour);
  sun.intensity = light.strength;
  around.color.set(light.sky);
  around.groundColor.set(light.bounce);
  around.intensity = light.fill;
  shadow.bias = -0.0022 / (2 * away);
  shadow.normalBias = 0.012 * Math.max(1, coarse);
  shadow.radius = 3 / coarse;
  Object.assign(shadow.camera, {
    left: -reach,
    right: reach,
    top: reach * high + TALLEST,
    bottom: -reach * high,
    near: 0,
    far: 2 * away,
  });
  shadow.camera.updateProjectionMatrix();
};

const ground = () => {
  const material = unlined(new THREE.ShadowMaterial({ opacity: 0.28 }));
  const floor = new THREE.Mesh(new THREE.CircleGeometry(40, 96), material);
  floor.rotation.x = -Math.PI / 2;
  floor.receiveShadow = true;
  return floor;
};

const actor = (root, gradientMap) => {
  const meshes = [];
  const bones = new Map();
  root.updateMatrixWorld(true);
  root.traverse((node) => {
    if (node.isMesh) {
      paint(node, gradientMap);
      node.frustumCulled = false;
      meshes.push(node);
    } else if (node.isBone) {
      const above = node.parent.getWorldQuaternion(new THREE.Quaternion());
      bones.set(node.name, {
        node,
        place: node.position.clone(),
        rest: node.quaternion.clone(),
        above,
        back: above.clone().invert(),
      });
    }
  });
  return { root, meshes, bones };
};

const place = ({ root }, [x, z, heading], [, across, down, scale]) => {
  root.position.set(x + across / MILLIMETRES, -down / MILLIMETRES, z);
  root.rotation.y = THREE.MathUtils.degToRad(heading);
  root.scale.setScalar(scale);
};

const pose = ({ bones }, turns, shift) => {
  for (const { node, rest } of bones.values()) {
    node.quaternion.copy(rest);
  }
  const hips = bones.get("hips");
  hips.node.position.set(...shift).applyQuaternion(hips.back).add(hips.place);
  const angle = new THREE.Euler();
  const turned = new THREE.Quaternion();
  const twisted = new THREE.Quaternion();
  for (const [name, degrees] of Object.entries(turns)) {
    const { node, rest, above, back } = bones.get(name);
    const [x, y, z, twist] = degrees.map(THREE.MathUtils.degToRad);
    turned.setFromEuler(angle.set(x, y, z, "YXZ"));
    twisted.setFromAxisAngle(LENGTH, twist);
    node.quaternion.copy(back).multiply(turned).multiply(above).multiply(rest).multiply(twisted);
  }
};

const show = ({ meshes }, groups, shapes, thickness) => {
  for (const mesh of meshes) {
    mesh.visible = groups.has(mesh.userData.group);
    for (const [name, index] of Object.entries(mesh.morphTargetDictionary ?? {})) {
      mesh.morphTargetInfluences[index] = shapes[name] ?? 0;
    }
    outline(mesh.material, thickness);
  }
};

const grip = (holder, side, { root, meshes }, thickness) => {
  holder.root.getObjectByName(`${side}Grip`).add(root);
  root.scale.x = side === "right" ? -1 : 1;
  root.visible = true;
  for (const { material } of meshes) {
    outline(material, thickness);
  }
};

const counted = (casts) => {
  const most = new Map();
  for (const cast of casts) {
    const counts = new Map();
    for (const url of cast.flatMap(({ model, holds }) => [model, ...Object.values(holds)])) {
      counts.set(url, (counts.get(url) ?? 0) + 1);
      most.set(url, Math.max(most.get(url) ?? 0, counts.get(url)));
    }
  }
  return most;
};

const furnished = async (stages, loader, renderer, gradientMap) => {
  const anisotropy = renderer.capabilities.getMaxAnisotropy();
  const pictures = new THREE.TextureLoader();
  const models = new Map();
  const copy = async (url) => {
    if (!models.has(url)) {
      models.set(url, loader.loadAsync(url));
    }
    return (await models.get(url)).scene.clone();
  };
  const load = async (url) => prepared(await pictures.loadAsync(url), anisotropy);
  const worlds = new Map();
  for (const { world } of stages) {
    if (world && !worlds.has(world.ref)) {
      const tools = { load, copy, gradientMap, anisotropy };
      worlds.set(world.ref, await surroundings(world, tools));
    }
  }
  return worlds;
};

export const theatre = async (stages) => {
  const renderer = new THREE.WebGLRenderer({
    alpha: true,
    antialias: true,
    preserveDrawingBuffer: true,
    stencil: stages.some(({ world }) => world),
  });
  renderer.setClearColor("#000000", 0);
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFShadowMap;
  const outlined = new OutlineEffect(renderer, { defaultColor: [0.1, 0.06, 0.06] });
  const scene = new THREE.Scene();
  const sun = sunlight();
  const around = new THREE.HemisphereLight();
  const floor = ground();
  scene.add(around, sun, sun.target, floor);
  const camera = new THREE.PerspectiveCamera();
  const gradientMap = toonSteps();
  const loader = new GLTFLoader();
  const worlds = await furnished(stages, loader, renderer, gradientMap);
  scene.add(...[...worlds.values()].map(({ set }) => set));
  const actors = new Map();
  for (const [url, count] of counted(stages.map(({ cast }) => cast))) {
    const { scene: root } = await loader.loadAsync(url);
    const roots = [root, ...Array.from({ length: count - 1 }, () => clone(root))];
    actors.set(
      url,
      roots.map((one) => actor(one, gradientMap)),
    );
    scene.add(...roots);
  }

  const look = ({ position, target, fov }, moved, stretch, line) => {
    const half = Math.tan(THREE.MathUtils.degToRad(fov / 2)) * stretch;
    const away = new THREE.Vector3(...moved);
    camera.fov = 2 * THREE.MathUtils.radToDeg(Math.atan(half));
    camera.near = NEAREST;
    camera.position.set(...position).add(away);
    camera.lookAt(new THREE.Vector3(...target).add(away));
    const sight = new THREE.Vector3(...target).sub(new THREE.Vector3(...position));
    return (x, z) => {
      const far = new THREE.Vector3(x, 0, z).sub(away).add(sight).dot(sight) / sight.lengthSq();
      return line / Math.max(NEAREST, far);
    };
  };

  const enter = (cast, thickness) => {
    const free = new Map([...actors].map(([url, instances]) => [url, [...instances]]));
    return cast.map((member) => {
      const drawn = free.get(member.model).shift();
      const [x, z] = member.place;
      const [opacity, , , scale] = member.motion;
      const line = thickness(x, z) * scale;
      place(drawn, member.place, member.motion);
      pose(drawn, member.turns, member.shift);
      show(drawn, new Set(member.groups), member.shapes, line);
      for (const [side, url] of Object.entries(member.holds)) {
        grip(drawn, side, free.get(url).shift(), line);
      }
      return { opacity, root: drawn.root };
    });
  };

  const surround = (world, pictures, thickness) => {
    floor.visible = !world;
    for (const { set } of worlds.values()) {
      set.visible = false;
    }
    if (!world) {
      return null;
    }
    const found = worlds.get(world.ref);
    found.set.visible = true;
    found.show(pictures);
    found.line(thickness);
    return found;
  };

  const draw = (canvas, { view, size, reach, world }, { cast, moved, pictures }) => {
    const [width, height] = size;
    const side = Math.max(width, height);
    for (const { root } of [...actors.values()].flat()) {
      root.visible = false;
    }
    const thickness = look(view, moved, side / height, (LINE * height) / side);
    camera.far = world ? FARTHEST : FAR;
    camera.updateProjectionMatrix();
    const surrounding = surround(world, pictures, thickness);
    shine(sun, around, surrounding ? surrounding.light : LIGHT, reach);
    const shown = enter(cast, thickness);
    // Exception: the effect replaces the renderer's autoClear with its own.
    outlined.autoClear = !surrounding;
    renderer.setSize(width, height, false);
    // Exception: the outline is as wide as it is high only in a square, so the picture is cut from
    // the middle of one.
    renderer.setViewport((width - side) / 2, (height - side) / 2, side, side);
    Object.assign(canvas, { width, height });
    const context = canvas.getContext("2d");
    context.globalCompositeOperation = "lighter";
    const opacities = shown.map(({ opacity }) => opacity);
    const levels = [...new Set(surrounding ? [...opacities, 1] : opacities)];
    levels.sort((a, b) => a - b);
    levels.forEach((level, index) => {
      for (const { opacity, root } of shown) {
        root.visible = opacity >= level;
      }
      surrounding?.lay(renderer, scene, camera);
      outlined.render(scene, camera);
      context.globalAlpha = level - (levels[index - 1] ?? 0);
      context.drawImage(renderer.domElement, 0, 0);
    });
  };

  const settle = () => {
    const gl = renderer.getContext();
    gl.readPixels(0, 0, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, new Uint8Array(4));
  };

  return { draw, settle };
};
