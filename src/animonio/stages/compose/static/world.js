import * as THREE from "three";
import { CASTS, outline, paint, unlined } from "./paint.js";

const FAINTEST = 0.02;
const DARKEN = {
  vertexShader: `
    #include <common>
    #include <morphtarget_pars_vertex>
    #include <skinning_pars_vertex>
    uniform vec3 sunward;
    void main() {
      #include <skinbase_vertex>
      #include <begin_vertex>
      #include <morphtarget_vertex>
      #include <skinning_vertex>
      vec4 place = modelMatrix * vec4(transformed, 1.0);
      place.xz -= sunward.xz * max(place.y, 0.0) / sunward.y;
      place.y = 0.0;
      gl_Position = projectionMatrix * viewMatrix * place;
    }`,
  fragmentShader: `
    uniform float darkness;
    void main() {
      gl_FragColor = vec4(0.0, 0.0, 0.0, darkness);
    }`,
};

const darkening = () =>
  new THREE.ShaderMaterial({
    ...DARKEN,
    uniforms: { sunward: { value: new THREE.Vector3() }, darkness: { value: 0 } },
    side: THREE.DoubleSide,
    transparent: true,
    depthWrite: false,
    polygonOffset: true,
    polygonOffsetFactor: -1,
    polygonOffsetUnits: -4,
    // Exception: the stencil lets every pixel darken once, however many surfaces lie over it.
    stencilWrite: true,
    stencilFunc: THREE.EqualStencilFunc,
    stencilRef: 0,
    stencilZPass: THREE.IncrementStencilOp,
  });

const plain = (colour, offset) =>
  new THREE.MeshBasicMaterial({
    color: colour,
    polygonOffset: true,
    polygonOffsetFactor: offset,
    polygonOffsetUnits: 4 * offset,
  });

const printed = (texture) =>
  // Exception: colours multiplied by their opacity keep the soft edges of a picture without a dark
  // rim, and need a blending that does not multiply them again.
  unlined(
    new THREE.MeshBasicMaterial({
      map: texture,
      transparent: true,
      side: THREE.DoubleSide,
      blending: THREE.CustomBlending,
      blendSrc: THREE.OneFactor,
      blendDst: THREE.OneMinusSrcAlphaFactor,
    }),
  );

export const prepared = (texture, anisotropy) =>
  Object.assign(texture, {
    colorSpace: THREE.SRGBColorSpace,
    premultiplyAlpha: true,
    anisotropy,
  });

const layered = (geometry, colour, offset, texture) => {
  const under = new THREE.Mesh(geometry, plain(colour, offset));
  if (!texture) {
    return [under];
  }
  const over = new THREE.Mesh(geometry, printed(texture));
  Object.assign(over.material, {
    depthWrite: false,
    polygonOffset: true,
    polygonOffsetFactor: offset,
    polygonOffsetUnits: 4 * offset,
  });
  over.renderOrder = 1;
  return [under, over];
};

const enclosure = async ({ edges, ground, backdrop }, load) => {
  const { left, right, back, front, top } = edges;
  const [width, length] = [left + right, back + front];
  const middle = (right - left) / 2;
  const flat = new THREE.PlaneGeometry(width, length).rotateX(-Math.PI / 2);
  flat.translate(middle, 0, (front - back) / 2);
  const upright = new THREE.PlaneGeometry(width, top).translate(middle, top / 2, -back);
  const paving = ground.picture && (await load(ground.picture));
  if (paving && ground.tile) {
    const { width: across, height: down } = paving.image;
    paving.wrapS = THREE.RepeatWrapping;
    paving.wrapT = THREE.RepeatWrapping;
    paving.repeat.set(width / ground.tile, (length * across) / (ground.tile * down));
  }
  const scene = new THREE.Scene();
  scene.add(
    ...layered(upright, backdrop.colour, 1, backdrop.picture && (await load(backdrop.picture))),
    ...layered(flat, ground.colour, 0, paving),
  );
  return scene;
};

const upright = (texture) => {
  const mesh = new THREE.Mesh(new THREE.PlaneGeometry(1, 1).translate(0, 0.5, 0), printed(texture));
  mesh.material.alphaTest = FAINTEST;
  return mesh;
};

const fit = (mesh, height) => {
  const { width, height: down } = mesh.material.map.image;
  mesh.scale.set((height * width) / down, height, 1);
};

const model = (root, height, lift, gradientMap) => {
  const box = new THREE.Box3().setFromObject(root);
  const scale = height / (box.max.y - box.min.y);
  root.scale.multiplyScalar(scale);
  root.position.y = lift - box.min.y * scale;
  root.traverse((node) => {
    if (node.isMesh) {
      paint(node, gradientMap);
      // Exception: the shadow map covers only the ground that the characters use, so shadows on a
      // thing would end where it does.
      node.castShadow = false;
      node.receiveShadow = false;
    }
  });
  return root;
};

const thing = async (made, { load, copy, gradientMap, anisotropy }) => {
  const { at, height, turn } = made;
  const holder = new THREE.Group();
  holder.position.set(at[0], 0, at[2]);
  holder.rotation.y = THREE.MathUtils.degToRad(turn);
  if (made.model) {
    holder.add(model(await copy(made.model), height, at[1], gradientMap));
    return { holder, at };
  }
  const texture = made.picture
    ? await load(made.picture)
    : prepared(new THREE.Texture(), anisotropy);
  const mesh = upright(texture);
  mesh.position.y = at[1];
  if (made.picture) {
    fit(mesh, height);
  }
  holder.add(mesh);
  return { holder, at, clip: made.picture ? null : { mesh, texture, height } };
};

export const surroundings = async (world, tools) => {
  const floor = await enclosure(world, tools.load);
  const things = [];
  for (const made of world.things) {
    // Exception: one after the other, because the renderer draws in the order in which materials were
    // made, and that order decides which of two surfaces at the same depth shows.
    things.push(await thing(made, tools));
  }
  const set = new THREE.Group();
  set.add(...things.map(({ holder }) => holder));
  const shade = darkening();
  shade.uniforms.sunward.value.set(...world.light.sunward);
  shade.uniforms.darkness.value = world.light.shadow;
  const clips = things.filter(({ clip }) => clip).map(({ clip }) => clip);

  const show = (pictures) => {
    clips.forEach(({ mesh, texture, height }, index) => {
      if (texture.image !== pictures[index]) {
        texture.image = pictures[index];
        texture.needsUpdate = true;
        fit(mesh, height);
      }
    });
  };

  const line = (thickness) => {
    for (const { holder, at } of things) {
      holder.traverse((node) => {
        if (node.isMesh) {
          outline(node.material, thickness(at[0], at[2]));
        }
      });
    }
  };

  const lay = (renderer, scene, camera) => {
    const { shadowMap } = renderer;
    renderer.render(floor, camera);
    renderer.autoClear = false;
    shadowMap.autoUpdate = false;
    camera.layers.set(CASTS);
    scene.overrideMaterial = shade;
    renderer.render(scene, camera);
    scene.overrideMaterial = null;
    camera.layers.set(0);
    shadowMap.autoUpdate = true;
    renderer.autoClear = true;
  };

  return { set, light: world.light, show, line, lay };
};
