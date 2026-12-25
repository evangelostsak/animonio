import * as THREE from "three";
import { GLTFLoader } from "./three/gltf-loader.js";
import { OutlineEffect } from "./three/outline-effect.js";
import { clone } from "./three/skeleton-utils.js";

const LENGTH = new THREE.Vector3(0, 1, 0);
const SUNWARD = new THREE.Vector3(1.1, 2.4, 1.9).normalize();
const SUN_HEIGHT = 4;
const TALLEST = 1.1;
const SMALL = { reach: 1.6, pixels: 2048 };
const LARGE_PIXELS = 4096;
const FINE = 2.6 / SMALL.pixels;
const LINE = 0.0022;
const MILLIMETRES = 1000;
const UNLIT = { visible: false };
const SHADINGS = {
  clean: { lit: true, outline: true, casts: true, receives: false },
  soft: { lit: true, outline: false, casts: false, receives: false },
  flat: { lit: false, outline: false, casts: false, receives: false },
};
const FULL = { lit: true, outline: true, casts: true, receives: true };

const toonSteps = () => {
  const steps = new THREE.DataTexture(new Uint8Array([165, 215, 255, 255]), 4, 1, THREE.RedFormat);
  steps.minFilter = THREE.NearestFilter;
  steps.magFilter = THREE.NearestFilter;
  steps.needsUpdate = true;
  return steps;
};

const sunlight = () => {
  const sun = new THREE.DirectionalLight("#fff4e0", 2);
  sun.castShadow = true;
  return sun;
};

const shine = (sun, [x, z, reach]) => {
  const { shadow, target, position } = sun;
  const pixels = reach > SMALL.reach ? LARGE_PIXELS : SMALL.pixels;
  if (shadow.mapSize.x !== pixels) {
    shadow.map?.dispose();
    shadow.map = null;
    shadow.mapSize.set(pixels, pixels);
  }
  const coarse = (2 * reach) / pixels / FINE;
  const away = reach + SUN_HEIGHT;
  target.position.set(x, 0, z);
  position.copy(SUNWARD).multiplyScalar(away).add(target.position);
  shadow.bias = -0.0022 / (2 * away);
  shadow.normalBias = 0.012 * Math.max(1, coarse);
  shadow.radius = 3 / coarse;
  Object.assign(shadow.camera, {
    left: -reach,
    right: reach,
    top: reach * SUNWARD.y + TALLEST,
    bottom: -reach * SUNWARD.y,
    near: 0,
    far: 2 * away,
  });
  shadow.camera.updateProjectionMatrix();
};

const ground = () => {
  const material = new THREE.ShadowMaterial({ opacity: 0.28 });
  material.userData.outlineParameters = UNLIT;
  const floor = new THREE.Mesh(new THREE.CircleGeometry(40, 96), material);
  floor.rotation.x = -Math.PI / 2;
  floor.receiveShadow = true;
  return floor;
};

const painted = (source, shading, gradientMap) => {
  const { color, map, transparent, opacity, depthWrite } = source;
  const look = { color, map, transparent, opacity, depthWrite };
  const material = shading.lit
    ? new THREE.MeshToonMaterial({ ...look, gradientMap })
    : new THREE.MeshBasicMaterial({ ...look, side: THREE.DoubleSide });
  material.userData.outlineParameters = shading.outline ? {} : UNLIT;
  return material;
};

const actor = (root, gradientMap) => {
  const meshes = [];
  const bones = new Map();
  root.updateMatrixWorld(true);
  root.traverse((node) => {
    if (node.isMesh) {
      const shading = SHADINGS[node.userData.shading] ?? FULL;
      node.material = painted(node.material, shading, gradientMap);
      node.castShadow = shading.casts;
      node.receiveShadow = shading.receives;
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
    if (mesh.material.userData.outlineParameters !== UNLIT) {
      mesh.material.userData.outlineParameters.thickness = thickness;
    }
  }
};

const counted = (casts) => {
  const most = new Map();
  for (const cast of casts) {
    const counts = new Map();
    for (const { model } of cast) {
      counts.set(model, (counts.get(model) ?? 0) + 1);
      most.set(model, Math.max(most.get(model) ?? 0, counts.get(model)));
    }
  }
  return most;
};

export const theatre = async (casts) => {
  const renderer = new THREE.WebGLRenderer({
    alpha: true,
    antialias: true,
    preserveDrawingBuffer: true,
  });
  renderer.setClearColor("#000000", 0);
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFShadowMap;
  const outlined = new OutlineEffect(renderer, { defaultColor: [0.1, 0.06, 0.06] });
  // Exception: the effect replaces the renderer's autoClear with its own, which starts undefined.
  outlined.autoClear = true;
  const scene = new THREE.Scene();
  const sun = sunlight();
  scene.add(new THREE.HemisphereLight("#ffffff", "#e6d2bc", 2), sun, sun.target, ground());
  const camera = new THREE.PerspectiveCamera();
  const gradientMap = toonSteps();
  const loader = new GLTFLoader();
  const actors = new Map();
  for (const [url, count] of counted(casts)) {
    const { scene: root } = await loader.loadAsync(url);
    const roots = [root, ...Array.from({ length: count - 1 }, () => clone(root))];
    actors.set(
      url,
      roots.map((one) => actor(one, gradientMap)),
    );
    scene.add(...roots);
  }

  const look = ({ position, target, fov }, stretch) => {
    const half = Math.tan(THREE.MathUtils.degToRad(fov / 2)) * stretch;
    camera.fov = 2 * THREE.MathUtils.radToDeg(Math.atan(half));
    camera.near = 0.05;
    camera.far = 50;
    camera.position.set(...position);
    camera.lookAt(...target);
    camera.updateProjectionMatrix();
    return new THREE.Vector3(...target).sub(camera.position);
  };

  const enter = (cast, sight, line) => {
    const free = new Map([...actors].map(([url, instances]) => [url, [...instances]]));
    return cast.map((member) => {
      const drawn = free.get(member.model).shift();
      const [x, z] = member.place;
      const [opacity, , , scale] = member.motion;
      const far = new THREE.Vector3(x, 0, z).add(sight).dot(sight) / sight.lengthSq();
      place(drawn, member.place, member.motion);
      pose(drawn, member.turns, member.shift);
      show(drawn, new Set(member.groups), member.shapes, (line * scale) / far);
      return { opacity, root: drawn.root };
    });
  };

  const draw = (canvas, { view, size, reach }, cast) => {
    const [width, height] = size;
    const side = Math.max(width, height);
    for (const { root } of [...actors.values()].flat()) {
      root.visible = false;
    }
    shine(sun, reach);
    const shown = enter(cast, look(view, side / height), (LINE * height) / side);
    renderer.setSize(width, height, false);
    // Exception: the outline is as wide as it is high only in a square, so the picture is cut from
    // the middle of one.
    renderer.setViewport((width - side) / 2, (height - side) / 2, side, side);
    Object.assign(canvas, { width, height });
    const context = canvas.getContext("2d");
    context.globalCompositeOperation = "lighter";
    const levels = [...new Set(shown.map(({ opacity }) => opacity))].sort((a, b) => a - b);
    levels.forEach((level, index) => {
      for (const { opacity, root } of shown) {
        root.visible = opacity >= level;
      }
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
