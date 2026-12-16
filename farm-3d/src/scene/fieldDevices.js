// 每个地块的摄像头与土壤探针：绿色高亮标注，可点击查看
import * as THREE from 'three';
import { CSS2DObject } from 'three/addons/renderers/CSS2DRenderer.js';
import { PLOTS } from '../layout.js';

const metal = new THREE.MeshStandardMaterial({ color: 0xcbd5df, roughness: 0.45, metalness: 0.55 });
const white = new THREE.MeshStandardMaterial({ color: 0xf4f7fa, roughness: 0.55, metalness: 0.1 });
const dark = new THREE.MeshStandardMaterial({ color: 0x152027, roughness: 0.4, metalness: 0.45 });
const green = new THREE.MeshBasicMaterial({ color: new THREE.Color(0.25, 3.2, 1.2) });
const amber = new THREE.MeshBasicMaterial({ color: new THREE.Color(3.2, 1.8, 0.25) });

function makeCamera(plot) {
  const g = new THREE.Group();
  const base = new THREE.Mesh(new THREE.CylinderGeometry(0.28, 0.36, 0.35, 12), white);
  base.position.y = 0.18;
  const pole = new THREE.Mesh(new THREE.CylinderGeometry(0.07, 0.1, 4.7, 8), metal);
  pole.position.y = 2.6;
  const head = new THREE.Group();
  head.position.y = 5.0;
  const arm = new THREE.Mesh(new THREE.BoxGeometry(0.7, 0.16, 0.18), white);
  arm.position.x = 0.25;
  const body = new THREE.Mesh(new THREE.BoxGeometry(0.72, 0.42, 0.4), white);
  body.position.set(0.75, 0, 0);
  const lens = new THREE.Mesh(new THREE.CylinderGeometry(0.13, 0.16, 0.18, 16), dark);
  lens.rotation.z = Math.PI / 2;
  lens.position.set(1.14, 0, 0);
  const led = new THREE.Mesh(new THREE.SphereGeometry(0.06, 8, 6), green);
  led.position.set(0.75, 0.25, 0.2);
  head.add(arm, body, lens, led);
  const halo = new THREE.Mesh(new THREE.RingGeometry(0.55, 0.85, 28).rotateX(-Math.PI / 2), new THREE.MeshBasicMaterial({ color: 0x22c55e, transparent: true, opacity: 0.75, side: THREE.DoubleSide }));
  halo.position.y = 0.04;
  g.add(base, pole, head, halo);
  const label = document.createElement('div');
  label.className = 'tag tag-device';
  label.dataset.pick = `camera:${plot.id}`;
  label.innerHTML = `<b>${plot.id}</b><span class="v">摄像头</span>`;
  const lab = new CSS2DObject(label);
  lab.position.y = 6.0;
  g.add(lab);
  g.userData.pick = { type: 'camera', id: plot.id };
  return { g, led };
}

function makeProbe(plot) {
  const g = new THREE.Group();
  const stake = new THREE.Mesh(new THREE.CylinderGeometry(0.045, 0.045, 1.8, 7), metal);
  stake.position.y = 0.9;
  const cap = new THREE.Mesh(new THREE.CylinderGeometry(0.13, 0.17, 0.26, 12), white);
  cap.position.y = 1.9;
  const antenna = new THREE.Mesh(new THREE.CylinderGeometry(0.02, 0.02, 0.55, 6), metal);
  antenna.position.y = 2.35;
  const light = new THREE.Mesh(new THREE.SphereGeometry(0.07, 8, 6), amber);
  light.position.y = 2.68;
  const ring = new THREE.Mesh(new THREE.RingGeometry(0.40, 0.64, 24).rotateX(-Math.PI / 2), new THREE.MeshBasicMaterial({ color: 0x22c55e, transparent: true, opacity: 0.82, side: THREE.DoubleSide }));
  ring.position.y = 0.04;
  g.add(stake, cap, antenna, light, ring);
  const label = document.createElement('div');
  label.className = 'tag tag-device';
  label.dataset.pick = `probe:${plot.id}`;
  label.innerHTML = `<b>${plot.id}</b><span class="v">探针</span>`;
  const lab = new CSS2DObject(label);
  lab.position.y = 2.15;
  g.add(lab);
  g.userData.pick = { type: 'probe', id: plot.id };
  return { g, light, ring };
}

function hashId(id) {
  return [...id].reduce((s, c) => s + c.charCodeAt(0), 0);
}

function probeValues(plot) {
  const h = hashId(plot.id);
  return {
    temp: +(18 + (h % 75) / 10).toFixed(1),
    moisture: 38 + (h % 34),
    ph: +(6.1 + (h % 13) / 10).toFixed(1),
    salt: +(0.8 + (h % 15) / 10).toFixed(1),
    n: 80 + (h % 60),
    p: 18 + (h % 20),
    k: 110 + (h % 60),
  };
}

export function createFieldDevices(scene) {
  const group = new THREE.Group();
  scene.add(group);
  const pickables = [];
  const cameras = {};
  const probes = {};

  for (const plot of PLOTS) {
    const circle = !!plot.circle;
    const camPos = circle
      ? [plot.x + plot.r * 0.82, plot.z - plot.r * 0.22]
      : [plot.x + plot.w / 2 - 2.4, plot.z - plot.d / 2 + 2.4];
    const probePos = circle
      ? [plot.x - plot.r * 0.72, plot.z + plot.r * 0.46]
      : [plot.x - plot.w / 2 + 3.2, plot.z + plot.d / 2 - 3.2];

    const cam = makeCamera(plot);
    cam.g.position.set(camPos[0], 0, camPos[1]);
    cam.g.scale.setScalar(1.5);
    cam.g.rotation.y = Math.PI * (0.2 + (hashId(plot.id) % 5) / 9);
    cam.g.userData.pick = { type: 'camera', id: plot.id };
    group.add(cam.g);
    pickables.push(cam.g);

    const probe = makeProbe(plot);
    probe.g.position.set(probePos[0], 0, probePos[1]);
    probe.g.scale.setScalar(1.7);
    probe.g.userData.pick = { type: 'probe', id: plot.id };
    group.add(probe.g);
    pickables.push(probe.g);

    cameras[plot.id] = { ...cam };
    probes[plot.id] = { ...probe, plot, values: probeValues(plot) };
  }

  return {
    group,
    pickables,
    cameras,
    probes,
    getProbeData(id) {
      return probes[id]?.values || null;
    },
  };
}
