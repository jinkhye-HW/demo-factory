import { useEffect, useRef } from 'react'
import * as THREE from 'three'
import { RoundedBoxGeometry } from 'three/examples/jsm/geometries/RoundedBoxGeometry.js'

// The living background tells the product in one picture, left to right:
// meeting notes ride a belt into the Huawei factory, finished demos come out on tablets,
// and the laptop at the end runs the app. When `busy`, everything speeds up.
const C = {
  slab: '#FFFFFF', slabSide: '#EBCFD4', road: '#3B3A42', white: '#FFFFFF', blush: '#F8E4E7',
  pink: '#DE6B78', rose: '#CF3B4D', ink: '#2B2A31', peach: '#FFD3BF', leaf: '#8FD3AE', sakura: '#F2B9C1',
  trunk: '#9C7A6B', glass: '#D9ECF7', steel: '#8B8A94', wood: '#E9D2C4',
}

const mat = (c: string, o: Partial<THREE.MeshStandardMaterialParameters> = {}) =>
  new THREE.MeshStandardMaterial({ color: c, roughness: 0.55, metalness: 0.02, ...o })

function box(w: number, h: number, d: number, m: THREE.Material | THREE.Material[], r = 0.25) {
  const g = r > 0 ? new RoundedBoxGeometry(w, h, d, 3, Math.min(r, w / 2, h / 2, d / 2)) : new THREE.BoxGeometry(w, h, d)
  const mesh = new THREE.Mesh(g, m)
  mesh.castShadow = mesh.receiveShadow = true
  return mesh
}
const at = <T extends THREE.Object3D>(o: T, x: number, y: number, z: number) => { o.position.set(x, y, z); return o }

function canvasTex(w: number, h: number, draw: (g: CanvasRenderingContext2D) => void) {
  const c = document.createElement('canvas'); c.width = w; c.height = h
  draw(c.getContext('2d')!)
  const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 4
  return t
}
const rr = (g: CanvasRenderingContext2D, x: number, y: number, w: number, h: number, r: number, fill: string) => {
  g.fillStyle = fill; g.beginPath(); g.roundRect(x, y, w, h, r); g.fill()
}

// a page of meeting notes: title line and bullet lines
const paperTex = () => canvasTex(128, 160, g => {
  g.fillStyle = '#fff'; g.fillRect(0, 0, 128, 160)
  rr(g, 14, 16, 70, 10, 3, '#2B2A31')
  for (let i = 0; i < 7; i++) { rr(g, 14, 42 + i * 15, 6, 6, 3, '#CF3B4D'); rr(g, 26, 42 + i * 15, 88 - (i % 3) * 18, 6, 3, '#D9D3D6') }
})

// the demo app on the laptop: rows fill in as it is "built"
function drawApp(g: CanvasRenderingContext2D, step: number) {
  g.fillStyle = '#FBF9F9'; g.fillRect(0, 0, 512, 320)
  g.fillStyle = '#CF3B4D'; g.fillRect(0, 0, 512, 40)
  rr(g, 18, 13, 70, 14, 4, '#fff'); rr(g, 420, 12, 74, 16, 8, 'rgba(255,255,255,.55)')
  rr(g, 16, 56, 150, 248, 10, '#fff')
  for (let i = 0; i < 6; i++) if (step > i) {
    rr(g, 26, 68 + i * 38, 130, 28, 6, i === 0 ? '#F3D3D7' : '#F5EEF0')
    rr(g, 34, 76 + i * 38, 70, 6, 3, '#2B2A31'); rr(g, 34, 86 + i * 38, 44, 5, 3, i % 3 === 1 ? '#CF3B4D' : '#9ED9B5')
  }
  rr(g, 180, 56, 316, 248, 10, '#fff')
  if (step > 1) { rr(g, 196, 72, 160, 16, 5, '#2B2A31'); rr(g, 196, 96, 100, 8, 4, '#C9C2C6') }
  if (step > 3) { rr(g, 196, 120, 284, 56, 8, '#F8E3E5'); rr(g, 210, 134, 110, 9, 4, '#CF3B4D'); rr(g, 210, 152, 200, 7, 4, '#D9A0A8') }
  if (step > 5) for (let i = 0; i < 3; i++) rr(g, 196, 190 + i * 20, 284 - i * 60, 9, 4, '#EFE7EA')
  if (step > 7) rr(g, 400, 262, 80, 26, 13, '#2B2A31')
}

function tree(kind: 'sakura' | 'leaf') {
  const t = new THREE.Group()
  t.add(at(box(0.32, 1.2, 0.32, mat(C.trunk), 0.08), 0, 0.6, 0))
  const m = mat(kind === 'sakura' ? C.sakura : C.leaf, { roughness: 0.8 })
  ;[[0, 1.9, 0, 1], [0.55, 1.6, 0.2, 0.7], [-0.5, 1.7, -0.25, 0.72], [0.1, 2.4, -0.2, 0.68]].forEach(([x, y, z, r]) => {
    const s = new THREE.Mesh(new THREE.IcosahedronGeometry(r, 1), m); s.castShadow = true; t.add(at(s, x, y, z))
  })
  return t
}

function conveyor(x0: number, x1: number, z: number) {
  const g = new THREE.Group(), len = x1 - x0, mid = (x0 + x1) / 2
  g.add(at(box(len, 0.45, 2, mat(C.ink), 0.18), mid, 1.5, z))
  for (let x = x0 + 0.8; x < x1; x += 3.2) g.add(at(box(0.35, 1.3, 1.7, mat(C.steel), 0.08), x, 0.65, z))
  const rollers: THREE.Mesh[] = []
  const rm = mat('#5A5963')
  for (let x = x0 + 0.4; x < x1; x += 0.9) {
    const r = new THREE.Mesh(new THREE.CylinderGeometry(0.14, 0.14, 2.05, 10), rm); r.rotation.x = Math.PI / 2
    g.add(at(r, x, 1.75, z)); rollers.push(r)
  }
  return { g, rollers }
}

function build(scene: THREE.Scene) {
  const world = new THREE.Group(); scene.add(world)
  const anim: ((dt: number, speed: number, t: number) => void)[] = []
  const logo = new THREE.TextureLoader().load('/brand/huawei-logo.png'); logo.colorSpace = THREE.SRGBColorSpace; logo.anisotropy = 4
  const flower = new THREE.TextureLoader().load('/brand/huawei-flower.png'); flower.colorSpace = THREE.SRGBColorSpace

  // island
  world.add(at(box(60, 2.4, 30, mat(C.slab), 1.1), 1, -1.2, 0))
  world.add(at(box(59, 5, 29, mat(C.slabSide, { roughness: 0.8 }), 1.4), 1, -3.6, 0))
  // a road along the front, with a dashed line
  world.add(at(box(58, 0.1, 3.4, mat(C.road, { roughness: 0.9 }), 0), 1, 0.05, 11))
  for (let x = -26; x < 30; x += 3.2) world.add(at(box(1.5, 0.04, 0.18, mat(C.white), 0), x, 0.12, 11))

  // 1. the notes desk: a stack of meeting notes waiting to go in
  const paper = new THREE.MeshStandardMaterial({ map: paperTex(), roughness: 0.9 })
  const sheetM = [mat('#F4F1F2'), mat('#F4F1F2'), paper, mat('#F4F1F2'), mat('#F4F1F2'), mat('#F4F1F2')]
  const sheetGeo = new THREE.BoxGeometry(1.7, 0.06, 2.1)
  const desk = new THREE.Group(); world.add(at(desk, -23, 0, 0))
  desk.add(at(box(4.4, 0.35, 3.4, mat(C.wood), 0.15), 0, 1.6, 0))
  ;[[-1.8, -1.3], [1.8, -1.3], [-1.8, 1.3], [1.8, 1.3]].forEach(([x, z]) => desk.add(at(box(0.25, 1.5, 0.25, mat(C.steel), 0.05), x, 0.75, z)))
  for (let i = 0; i < 6; i++) { const s = new THREE.Mesh(sheetGeo, sheetM); s.castShadow = true; s.rotation.y = (i % 3 - 1) * 0.08; desk.add(at(s, -0.6, 1.83 + i * 0.07, 0)) }
  const pen = new THREE.Mesh(new THREE.CylinderGeometry(0.09, 0.09, 1.8, 10), mat(C.rose)); pen.rotation.z = Math.PI / 2; pen.rotation.y = 0.5
  desk.add(at(pen, 1.2, 1.9, 0.6))

  // belt in: notes slide into the factory
  const beltIn = conveyor(-20.5, -8, 0); world.add(beltIn.g)
  const sheets = Array.from({ length: 5 }, (_, i) => {
    const s = new THREE.Mesh(sheetGeo, sheetM); s.castShadow = true; world.add(s); return { s, u: i / 5 }
  })

  // 2. the Huawei factory: one solid sawtooth roof (no overlapping parts), logo on the front
  const fac = new THREE.Group(); world.add(at(fac, 0, 0, -0.5))
  fac.add(at(box(16, 5.2, 10, mat(C.white), 0.3), 0, 2.6, 0))
  const prof = new THREE.Shape()
  prof.moveTo(-8, 0)
  for (let i = 0; i < 4; i++) { const x = -8 + i * 4; prof.lineTo(x, 2.4); prof.lineTo(x + 0.01, 2.4); prof.lineTo(x + 4, 0.6) }
  prof.lineTo(8, 0); prof.lineTo(-8, 0)
  const roofGeo = new THREE.ExtrudeGeometry(prof, { depth: 9.4, bevelEnabled: false })
  const roof = new THREE.Mesh(roofGeo, [mat(C.blush), mat(C.pink, { roughness: 0.35 })])
  roof.castShadow = roof.receiveShadow = true
  fac.add(at(roof, 0, 5.2, -4.7))
  const plate = box(6.6, 2.6, 0.2, mat(C.white), 0.1); fac.add(at(plate, -4.2, 2.9, 5.05))
  const logoPlane = new THREE.Mesh(new THREE.PlaneGeometry(2.3, 2.33), new THREE.MeshBasicMaterial({ map: logo, transparent: true }))
  fac.add(at(logoPlane, -4.2, 2.9, 5.17))
  fac.add(at(box(3.6, 3.4, 0.2, mat(C.ink), 0.1), 3.2, 1.7, 5.05)) // loading door
  for (let i = 0; i < 4; i++) fac.add(at(box(3.4, 0.08, 0.06, mat('#55545C'), 0), 3.2, 0.6 + i * 0.75, 5.17))
  // steam vents
  const puffs: { m: THREE.Mesh; base: THREE.Vector3; t: number }[] = []
  const steam = mat('#FFFFFF', { transparent: true, opacity: 0.9, roughness: 1 })
  ;[[-5, -2.5], [5, -2.5]].forEach(([x, z], k) => {
    const v = new THREE.Mesh(new THREE.CylinderGeometry(0.6, 0.7, 4.2, 18), mat(C.ink)); v.castShadow = true
    fac.add(at(v, x, 7.2, z)); fac.add(at(new THREE.Mesh(new THREE.CylinderGeometry(0.65, 0.65, 0.5, 18), mat(C.rose)), x, 8.6, z))
    for (let i = 0; i < 5; i++) {
      const p = new THREE.Mesh(new THREE.IcosahedronGeometry(0.6, 1), steam.clone()); fac.add(p)
      puffs.push({ m: p, base: new THREE.Vector3(x, 9.4, z), t: i / 5 + k * 0.1 })
    }
  })
  anim.push((dt, sp) => puffs.forEach(p => {
    p.t = (p.t + dt * 0.22 * sp) % 1
    p.m.position.set(p.base.x + p.t * 2.2, p.base.y + p.t * 5.5, p.base.z - p.t)
    p.m.scale.setScalar(0.5 + p.t * 1.5); (p.m.material as THREE.MeshStandardMaterial).opacity = 0.85 * (1 - p.t)
  }))

  // belt out: finished demos leave on tablets
  const beltOut = conveyor(8, 19.5, 0); world.add(beltOut.g)
  const tabM = [mat(C.ink), mat(C.ink), mat('#FFFFFF', { emissive: '#DE6B78', emissiveIntensity: 0.25 }), mat(C.ink), mat(C.ink), mat(C.ink)]
  const tabGeo = new RoundedBoxGeometry(1.5, 0.14, 2, 2, 0.06)
  const tablets = Array.from({ length: 4 }, (_, i) => {
    const s = new THREE.Mesh(tabGeo, tabM); s.castShadow = true; world.add(s); return { s, u: i / 4 }
  })
  anim.push((dt, sp) => {
    sheets.forEach(k => {
      k.u = (k.u + dt * 0.07 * sp) % 1
      k.s.position.set(-20 + k.u * 12, 2.04, 0); k.s.rotation.y = Math.sin(k.u * 9) * 0.06
      k.s.visible = k.u < 0.97
    })
    tablets.forEach(k => {
      k.u = (k.u + dt * 0.07 * sp) % 1
      k.s.position.set(8.5 + k.u * 10.5, 2.06, 0)
      k.s.visible = k.u > 0.02 && k.u < 0.97
    })
    ;[...beltIn.rollers, ...beltOut.rollers].forEach(r => { r.rotation.y += dt * 4 * sp })
  })

  // 3. the laptop running the demo; its screen fills in, then starts over
  const lap = new THREE.Group(); world.add(at(lap, 24.5, 0, 0)); lap.rotation.y = -0.35
  lap.add(at(box(8, 0.4, 5.4, mat('#E7E3E6'), 0.2), 0, 0.2, 0.4))
  lap.add(at(box(6.4, 0.06, 2.6, mat('#D4CED2'), 0.03), 0, 0.42, -0.2))
  const hinge = new THREE.Group(); lap.add(at(hinge, 0, 0.4, -2.3)); hinge.rotation.x = -0.22
  hinge.add(at(box(8, 5.2, 0.3, mat(C.ink), 0.2), 0, 2.6, 0))
  const scrCanvas = document.createElement('canvas'); scrCanvas.width = 512; scrCanvas.height = 320
  const sg = scrCanvas.getContext('2d')!; drawApp(sg, 0)
  const scrTex = new THREE.CanvasTexture(scrCanvas); scrTex.colorSpace = THREE.SRGBColorSpace; scrTex.anisotropy = 4
  hinge.add(at(new THREE.Mesh(new THREE.PlaneGeometry(7.4, 4.62), new THREE.MeshBasicMaterial({ map: scrTex })), 0, 2.65, 0.16))
  let step = 0, acc = 0
  anim.push((dt, sp) => {
    acc += dt * sp
    if (acc > 0.55) { acc = 0; step = (step + 1) % 14; drawApp(sg, Math.min(step, 9)); scrTex.needsUpdate = true }
  })

  // trees behind, a Huawei van on the road
  ;[[-24, -9, 'leaf'], [-18, -10, 'sakura'], [-12, -10.5, 'leaf'], [11, -10, 'sakura'], [17, -9.5, 'leaf'], [24, -10, 'sakura'], [28, -6, 'leaf'], [-27, -4, 'sakura']]
    .forEach(([x, z, k]) => world.add(at(tree(k as 'leaf' | 'sakura'), x as number, 0, z as number)))
  // a Huawei delivery van: one rounded body from a side profile, dark glass, red stripe, logo on the side
  const van = new THREE.Group()
  const side = new THREE.Shape()
  side.moveTo(-2.2, 0.35); side.lineTo(2.2, 0.35); side.lineTo(2.2, 1.05); side.lineTo(1.55, 1.3); side.lineTo(0.95, 2.25); side.lineTo(-2.2, 2.25); side.lineTo(-2.2, 0.35)
  const bodyGeo = new THREE.ExtrudeGeometry(side, { depth: 1.7, bevelEnabled: true, bevelSize: 0.15, bevelThickness: 0.15, bevelSegments: 4 })
  bodyGeo.translate(0, 0, -0.85)
  van.add(new THREE.Mesh(bodyGeo, mat(C.white, { roughness: 0.3 })))
  const glassM = new THREE.MeshStandardMaterial({ color: '#23242B', roughness: 0.15, metalness: 0.3, side: THREE.DoubleSide })
  const win = new THREE.Shape(); win.moveTo(0.15, 1.42); win.lineTo(1.2, 1.42); win.lineTo(0.82, 2.08); win.lineTo(0.15, 2.08); win.lineTo(0.15, 1.42)
  const stripe = new THREE.Shape(); stripe.moveTo(-2.15, 0.72); stripe.lineTo(2.25, 0.72); stripe.lineTo(2.25, 0.95); stripe.lineTo(-2.15, 0.95); stripe.lineTo(-2.15, 0.72)
  const logoM = new THREE.MeshBasicMaterial({ map: logo, transparent: true, side: THREE.DoubleSide })
  ;[1, -1].forEach(z => {
    van.add(at(new THREE.Mesh(new THREE.ShapeGeometry(win), glassM), 0, 0, z * 1.005))
    van.add(at(new THREE.Mesh(new THREE.ShapeGeometry(stripe), mat(C.rose, { side: THREE.DoubleSide })), 0, 0, z * 1.006))
    const l = new THREE.Mesh(new THREE.PlaneGeometry(0.85, 0.86), logoM); if (z < 0) l.rotation.y = Math.PI
    van.add(at(l, -1.0, 1.62, z * 1.008))
  })
  const shield = new THREE.Group(); van.add(at(shield, 1.27, 1.78, 0)); shield.rotation.z = 0.54
  const ws = new THREE.Mesh(new THREE.PlaneGeometry(1.75, 1.0), glassM); ws.rotation.y = Math.PI / 2; shield.add(at(ws, 0.17, 0, 0))
  ;[0.6, -0.6].forEach(z => {
    van.add(at(box(0.08, 0.16, 0.38, new THREE.MeshBasicMaterial({ color: '#FFF6D8' }), 0.04), 2.36, 0.88, z))
    van.add(at(box(0.08, 0.3, 0.2, new THREE.MeshBasicMaterial({ color: C.rose }), 0.04), -2.36, 1.3, z * 1.2))
  })
  ;[[-1.35, 1], [1.35, 1], [-1.35, -1], [1.35, -1]].forEach(([x, z]) => {
    const t = new THREE.Mesh(new THREE.CylinderGeometry(0.42, 0.42, 0.3, 24), mat(C.ink, { roughness: 0.8 })); t.rotation.x = Math.PI / 2; van.add(at(t, x, 0.42, z))
    const h = new THREE.Mesh(new THREE.CylinderGeometry(0.2, 0.2, 0.32, 16), mat('#C9C6CC', { metalness: 0.4, roughness: 0.3 })); h.rotation.x = Math.PI / 2; van.add(at(h, x, 0.42, z))
  })
  van.traverse(o => { o.castShadow = true }); world.add(van)
  let vu = 0
  anim.push((dt, sp) => { vu = (vu + dt * 0.04 * Math.min(sp, 2)) % 1; van.position.set(-28 + vu * 58, 0, 11.3); van.visible = vu > 0.02 && vu < 0.98 })

  // clouds
  const cloudM = mat('#FFFFFF', { roughness: 1 })
  const clouds = [[-20, 15, -8], [8, 18, -12], [26, 14, -4]].map(([x, y, z], i) => {
    const g = new THREE.Group()
    ;[[0, 0, 0, 1.8], [1.8, -0.3, 0.2, 1.3], [-1.7, -0.4, 0, 1.2], [0.6, 0.9, -0.2, 1.2]].forEach(([a, b, c, r]) => {
      const s = new THREE.Mesh(new THREE.IcosahedronGeometry(r, 2), cloudM); g.add(at(s, a, b, c))
    })
    scene.add(at(g, x, y, z)); return { g, s: 0.5 + i * 0.2 }
  })
  anim.push(dt => clouds.forEach(c => { c.g.position.x += dt * c.s; if (c.g.position.x > 36) c.g.position.x = -36 }))

  return { world, anim }
}

export function Town({ busy = false, mode = 'home' }: { busy?: boolean; mode?: 'home' | 'session' }) {
  const host = useRef<HTMLDivElement>(null)
  const state = useRef({ busy, mode })
  state.current = { busy, mode }

  useEffect(() => {
    const el = host.current!
    const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true })
    renderer.setPixelRatio(Math.min(devicePixelRatio, 2))
    renderer.shadowMap.enabled = true; renderer.shadowMap.type = THREE.PCFSoftShadowMap
    el.appendChild(renderer.domElement)

    const scene = new THREE.Scene()
    scene.add(new THREE.HemisphereLight('#FFFFFF', '#F3C2CE', 1.5))
    const sun = new THREE.DirectionalLight('#FFF6F2', 2.2)
    sun.position.set(18, 34, 22); sun.castShadow = true
    sun.shadow.mapSize.set(2048, 2048); Object.assign(sun.shadow.camera, { left: -40, right: 40, top: 40, bottom: -40, near: 1, far: 100 })
    sun.shadow.bias = -0.0005; sun.shadow.normalBias = 0.04; sun.shadow.radius = 4
    scene.add(sun)

    const { world, anim } = build(scene)
    const cam = new THREE.OrthographicCamera(-1, 1, 1, -1, -200, 400)
    const size = () => {
      const w = el.clientWidth, h = el.clientHeight
      if (!w || !h) return
      renderer.setSize(w, h)
      const home = state.current.mode === 'home'
      // home: island fills the top of the page, above the question; session: fits the sidebar corner
      const a = w / h, half = home ? Math.max(33, 54 / a) : 42 / a
      cam.left = -half * a; cam.right = half * a; cam.top = half; cam.bottom = -half
      if (home) cam.setViewOffset(w, h, 0, h * 0.2, w, h); else cam.clearViewOffset()
      cam.updateProjectionMatrix()
    }
    const ro = new ResizeObserver(size); ro.observe(el)

    const mouse = { x: 0, y: 0 }
    const onMove = (e: PointerEvent) => { mouse.x = e.clientX / innerWidth - 0.5; mouse.y = e.clientY / innerHeight - 0.5 }
    addEventListener('pointermove', onMove)

    const still = matchMedia('(prefers-reduced-motion: reduce)').matches
    const clock = new THREE.Clock()
    let speed = 1, yaw = 0, raf = 0, lastMode = state.current.mode, t = 0
    const frame = () => {
      const dt = Math.min(clock.getDelta(), 0.05)
      t += dt
      if (state.current.mode !== lastMode) { lastMode = state.current.mode; requestAnimationFrame(size) }
      speed += ((state.current.busy ? 3.2 : 1) - speed) * Math.min(1, dt * 2)
      anim.forEach(f => f(dt, speed, t))
      yaw += ((mouse.x * 0.18) - yaw) * Math.min(1, dt * 2)
      const ang = 1.12 + Math.sin(t * 0.08) * 0.08 + yaw
      cam.position.set(Math.cos(ang) * 60, 44 - mouse.y * 6, Math.sin(ang) * 60)
      cam.lookAt(1, 3, 0)
      world.position.y = Math.sin(t * 0.6) * 0.3
      renderer.render(scene, cam)
      if (!still) raf = requestAnimationFrame(frame)
    }
    frame()
    const vis = () => { cancelAnimationFrame(raf); if (!document.hidden && !still) { clock.getDelta(); raf = requestAnimationFrame(frame) } }
    document.addEventListener('visibilitychange', vis)

    return () => {
      cancelAnimationFrame(raf); ro.disconnect(); removeEventListener('pointermove', onMove)
      document.removeEventListener('visibilitychange', vis)
      renderer.dispose(); el.removeChild(renderer.domElement)
    }
  }, [])

  return <div ref={host} className={'town ' + mode} aria-hidden="true" />
}
