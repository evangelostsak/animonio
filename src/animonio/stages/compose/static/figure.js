import * as THREE from "three";
import { GLTFLoader } from "./three/gltf-loader.js";
import { OutlineEffect } from "./three/outline-effect.js";

const LENGTH = new THREE.Vector3(0, 1, 0);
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
  sun.position.set(1.1, 2.4, 1.9);
  sun.castShadow = true;
  sun.shadow.mapSize.set(2048, 2048);
  sun.shadow.bias = -0.0004;
  sun.shadow.normalBias = 0.012;
  sun.shadow.radius = 3;
  Object.assign(sun.shadow.camera, {
    left: -1.3,
    right: 1.3,
    top: 1.5,
    bottom: -1,
    near: 0.5,
    far: 6,
  });
  return sun;
};

const ground = () => {
  const material = new THREE.ShadowMaterial({ opacity: 0.28 });
  material.userData.outlineParameters = UNLIT;
  const floor = new THREE.Mesh(new THREE.CircleGeometry(9, 96), material);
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
  if (!shading.outline) {
    material.userData.outlineParameters = UNLIT;
  }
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

const show = ({ meshes }, groups, shapes) => {
  for (const mesh of meshes) {
    mesh.visible = groups.has(mesh.userData.group);
    for (const [name, index] of Object.entries(mesh.morphTargetDictionary ?? {})) {
      mesh.morphTargetInfluences[index] = shapes[name] ?? 0;
    }
  }
};

export const stage = async (urls) => {
  const renderer = new THREE.WebGLRenderer({
    alpha: true,
    antialias: true,
    preserveDrawingBuffer: true,
  });
  renderer.setClearColor("#000000", 0);
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFShadowMap;
  const outlined = new OutlineEffect(renderer, {
    defaultThickness: 0.0022,
    defaultColor: [0.1, 0.06, 0.06],
  });
  // Exception: the effect replaces the renderer's autoClear with its own, which starts undefined.
  outlined.autoClear = true;
  const scene = new THREE.Scene();
  scene.add(new THREE.HemisphereLight("#ffffff", "#e6d2bc", 2), sunlight(), ground());
  const camera = new THREE.PerspectiveCamera();
  const gradientMap = toonSteps();
  const loader = new GLTFLoader();
  const actors = new Map();
  for (const url of urls) {
    const { scene: root } = await loader.loadAsync(url);
    actors.set(url, actor(root, gradientMap));
    scene.add(root);
  }

  const draw = (canvas, figure, { turns, shapes, shift }) => {
    const { position, target, fov } = figure.view;
    const { width, height } = canvas;
    const drawn = actors.get(figure.model);
    for (const other of actors.values()) {
      other.root.visible = other === drawn;
    }
    pose(drawn, turns, shift);
    show(drawn, new Set(figure.groups), shapes);
    camera.fov = fov;
    camera.aspect = width / height;
    camera.near = 0.05;
    camera.far = 50;
    camera.position.set(...position);
    camera.lookAt(...target);
    camera.updateProjectionMatrix();
    renderer.setSize(width, height, false);
    outlined.render(scene, camera);
    const context = canvas.getContext("2d");
    context.clearRect(0, 0, width, height);
    context.drawImage(renderer.domElement, 0, 0);
  };

  const settle = () => {
    const gl = renderer.getContext();
    gl.readPixels(0, 0, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, new Uint8Array(4));
  };

  return { draw, settle };
};
