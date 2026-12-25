import * as THREE from "three";

export const CASTS = 1;
const UNLIT = { visible: false };
const SHADINGS = {
  clean: { lit: true, outline: true, casts: true, receives: false },
  soft: { lit: true, outline: false, casts: false, receives: false },
  flat: { lit: false, outline: false, casts: false, receives: false },
};
const FULL = { lit: true, outline: true, casts: true, receives: true };

export const toonSteps = () => {
  const steps = new THREE.DataTexture(new Uint8Array([165, 215, 255, 255]), 4, 1, THREE.RedFormat);
  steps.minFilter = THREE.NearestFilter;
  steps.magFilter = THREE.NearestFilter;
  steps.needsUpdate = true;
  return steps;
};

export const unlined = (material) => {
  material.userData.outlineParameters = UNLIT;
  return material;
};

export const outline = (material, thickness) => {
  if (material.userData.outlineParameters !== UNLIT) {
    material.userData.outlineParameters.thickness = thickness;
  }
};

const coloured = (source, shading, gradientMap) => {
  const { color, map, transparent, opacity, depthWrite } = source;
  const look = { color, map, transparent, opacity, depthWrite };
  const material = shading.lit
    ? new THREE.MeshToonMaterial({ ...look, gradientMap })
    : new THREE.MeshBasicMaterial({ ...look, side: THREE.DoubleSide });
  material.userData.outlineParameters = shading.outline ? {} : UNLIT;
  return material;
};

export const paint = (mesh, gradientMap) => {
  const shading = SHADINGS[mesh.userData.shading] ?? FULL;
  mesh.material = coloured(mesh.material, shading, gradientMap);
  mesh.castShadow = shading.casts;
  mesh.receiveShadow = shading.receives;
  if (shading.casts) {
    mesh.layers.enable(CASTS);
  }
};
