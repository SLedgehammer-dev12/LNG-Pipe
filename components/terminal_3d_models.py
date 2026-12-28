"""Three.js source blocks for the detailed ship, loading arm and piping models.

Plain (non f-string) JavaScript that ``terminal_3d_viewer`` splices into its page, so braces are
not doubled here. World axes: x runs ship -> shore, y is up with the sea at 0, z runs along the
berth with the bow towards -z.
"""

# Shared materials, instanced-part kit, pipe fittings and the hull form.
MODEL_KIT_JS = r"""
    // --- Detail kit: reflections, shared materials, instanced parts, pipe fittings ---
    const V3 = (x, y, z) => new THREE.Vector3(x, y, z);

    // Small sky/sea dome baked to an environment map so painted and stainless steel reflect something.
    const detailEnvMap = (function buildEnvMap() {
      const dome = new THREE.SphereGeometry(50, 24, 16);
      const sky = new THREE.Color(isNight ? 0x101a2c : 0x7fa6cc);
      const horizon = new THREE.Color(isNight ? 0x2b3a50 : 0xf2f6fa);
      const sea = new THREE.Color(isNight ? 0x060b14 : 0x2c4a5c);
      const colors = [];
      const py = dome.attributes.position;
      for (let i = 0; i < py.count; i++) {
        const h = py.getY(i) / 50;
        const c = h >= 0 ? horizon.clone().lerp(sky, Math.pow(h, 0.55)) : horizon.clone().lerp(sea, Math.min(1, -h * 6));
        colors.push(c.r, c.g, c.b);
      }
      dome.setAttribute('color', new THREE.Float32BufferAttribute(colors, 3));
      const envScene = new THREE.Scene();
      envScene.add(new THREE.Mesh(dome, new THREE.MeshBasicMaterial({ vertexColors: true, side: THREE.BackSide })));
      const pmrem = new THREE.PMREMGenerator(renderer);
      const tex = pmrem.fromScene(envScene, 0.02).texture;
      pmrem.dispose();
      return tex;
    })();
    function detailMat(color, roughness, metalness, extra) {
      return new THREE.MeshStandardMaterial(Object.assign(
        { color, roughness, metalness, envMap: detailEnvMap, envMapIntensity: isNight ? 0.5 : 0.55 }, extra || {}));
    }

    // Welded plate pattern: seams, slight tone change per plate and faint vertical streaks.
    function makePlateTexture(cols, rows, streaks) {
      const c = document.createElement('canvas');
      c.width = c.height = 512;
      const g = c.getContext('2d');
      let seed = 7;
      const rnd = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
      const w = 512 / cols, h = 512 / rows;
      for (let r = 0; r < rows; r++) for (let k = 0; k < cols; k++) {
        const tone = 240 + Math.round(rnd() * 13);
        g.fillStyle = 'rgb(' + tone + ',' + tone + ',' + tone + ')';
        g.fillRect(k * w, r * h, w + 1, h + 1);
      }
      for (let i = 0; i < streaks; i++) {
        g.fillStyle = 'rgba(120,95,70,' + (0.03 + rnd() * 0.06).toFixed(3) + ')';
        g.fillRect(rnd() * 512, rnd() * 380, 1 + rnd() * 3, 40 + rnd() * 120);
      }
      g.strokeStyle = 'rgba(90,100,110,0.35)';
      g.lineWidth = 1.5;
      for (let r = 0; r <= rows; r++) { g.beginPath(); g.moveTo(0, r * h); g.lineTo(512, r * h); g.stroke(); }
      for (let k = 0; k <= cols; k++) { g.beginPath(); g.moveTo(k * w, 0); g.lineTo(k * w, 512); g.stroke(); }
      const t = new THREE.CanvasTexture(c);
      t.wrapS = t.wrapT = THREE.RepeatWrapping;
      t.anisotropy = 8;
      return t;
    }

    const paintWhiteMat = detailMat(0xf1f3f4, 0.45, 0.05);
    const stainlessMat = detailMat(0xc9d1d8, 0.28, 0.85);
    const claddingMat = detailMat(0xe3e8ec, 0.34, 0.45);
    const galvMat = detailMat(0x8d979f, 0.55, 0.6);
    const darkSteelMat = detailMat(0x3c444c, 0.6, 0.5);
    const cableMat = detailMat(0x23282d, 0.5, 0.6);
    const safetyYellowMat = detailMat(0xd99a00, 0.45, 0.1);
    const actuatorRedMat = detailMat(0xb3211e, 0.42, 0.1);
    const armBlueMat = detailMat(0x154c80, 0.42, 0.1);
    const glassMat = detailMat(0x15222e, 0.12, 0.6, isNight ? { emissive: 0xffd58a, emissiveIntensity: 0.85 } : {});

    // Collects repeated boxes, cylinders, spheres and rings; flush() draws each kind/material in one call.
    function makePartKit(group) {
      const batches = new Map();
      const UP = V3(0, 1, 0);
      const unit = {
        cyl: new THREE.CylinderGeometry(1, 1, 1, 20),
        rod: new THREE.CylinderGeometry(1, 1, 1, 6, 1, true), // rails, rungs, bolts
        box: new THREE.BoxGeometry(1, 1, 1),
        ball: new THREE.SphereGeometry(1, 20, 14),
        ring: new THREE.TorusGeometry(1, 0.07, 6, 20).rotateX(Math.PI / 2)
      };
      function push(kind, mat, pos, quat, scale) {
        const key = kind + mat.uuid;
        if (!batches.has(key)) batches.set(key, { kind, mat, items: [] });
        batches.get(key).items.push(new THREE.Matrix4().compose(pos, quat, scale));
      }
      const along = axis => new THREE.Quaternion().setFromUnitVectors(UP, axis.clone().normalize());
      const kit = {
        cyl(mat, a, b, r) {
          const d = b.clone().sub(a);
          push(r < 0.12 ? 'rod' : 'cyl', mat, a.clone().lerp(b, 0.5), along(d), V3(r, d.length(), r));
        },
        beam(mat, a, b, w, h) {
          const d = b.clone().sub(a);
          push('box', mat, a.clone().lerp(b, 0.5), along(d), V3(w, d.length(), h));
        },
        disc(mat, p, axis, r, t) { push('cyl', mat, p, along(axis), V3(r, t, r)); },
        ring(mat, p, axis, r) { push('ring', mat, p, along(axis), V3(r, r, r)); },
        box(mat, x, y, z, sx, sy, sz, ry) {
          push('box', mat, V3(x, y, z), new THREE.Quaternion().setFromAxisAngle(UP, ry || 0), V3(sx, sy, sz));
        },
        ball(mat, x, y, z, sx, sy, sz) { push('ball', mat, V3(x, y, z), new THREE.Quaternion(), V3(sx, sy || sx, sz || sx)); },
        // Handrail: top + knee rail and posts along a polyline of deck-level points.
        rail(mat, pts, height, spacing) {
          for (let i = 0; i < pts.length - 1; i++) {
            const a = pts[i], b = pts[i + 1], len = a.distanceTo(b);
            [height, height * 0.5].forEach(h => kit.cyl(mat, V3(a.x, a.y + h, a.z), V3(b.x, b.y + h, b.z), 0.05));
            const n = Math.max(1, Math.round(len / spacing));
            for (let k = i === 0 ? 0 : 1; k <= n; k++) {
              const p = a.clone().lerp(b, k / n);
              kit.cyl(mat, p, V3(p.x, p.y + height, p.z), 0.05);
            }
          }
        },
        // Vertical caged ladder; `out` points away from the structure.
        ladder(mat, x, z, y0, y1, out) {
          const side = V3(-out.z, 0, out.x).multiplyScalar(0.28);
          [1, -1].forEach(s => kit.cyl(mat, V3(x + s * side.x, y0, z + s * side.z), V3(x + s * side.x, y1, z + s * side.z), 0.045));
          for (let y = y0 + 0.4; y < y1; y += 0.4) kit.cyl(mat, V3(x - side.x, y, z - side.z), V3(x + side.x, y, z + side.z), 0.03);
          for (let y = y0 + 2.4; y < y1; y += 1.4) kit.ring(mat, V3(x + out.x * 0.38, y, z + out.z * 0.38), UP, 0.45);
        },
        flush() {
          batches.forEach(({ kind, mat, items }) => {
            const m = new THREE.InstancedMesh(unit[kind], mat, items.length);
            items.forEach((mx, i) => m.setMatrixAt(i, mx));
            m.castShadow = true;
            m.receiveShadow = true;
            m.frustumCulled = false; // culling would use the unit part, not the spread of instances
            group.add(m);
          });
          batches.clear();
        }
      };
      return kit;
    }
    const siteKit = makePartKit(terminalGroup);

    // Bolted raised-face flange pair.
    function addFlangePair(kit, p, axis, r, mat) {
      const ax = axis.clone().normalize();
      const t = r * 0.2;
      [-0.62, 0.62].forEach(s => kit.disc(mat || stainlessMat, p.clone().addScaledVector(ax, s * t), ax, r * 1.5, t));
      const u = Math.abs(ax.y) > 0.9 ? V3(1, 0, 0) : V3(0, 1, 0).cross(ax).normalize();
      const v = ax.clone().cross(u);
      for (let k = 0; k < 10; k++) {
        const a = k * Math.PI / 5;
        const c = p.clone().addScaledVector(u, Math.cos(a) * r * 1.3).addScaledVector(v, Math.sin(a) * r * 1.3);
        kit.cyl(darkSteelMat, c.clone().addScaledVector(ax, -1.7 * t), c.clone().addScaledVector(ax, 1.7 * t), r * 0.075);
      }
    }

    // Flanged cryogenic valve with extended bonnet; 'esd' has a fail-safe actuator, 'hand' a handwheel.
    function addCryoValve(kit, p, axis, r, type) {
      const ax = axis.clone().normalize();
      [-1.7, 1.7].forEach(s => addFlangePair(kit, p.clone().addScaledVector(ax, s * r), ax, r));
      kit.cyl(stainlessMat, p.clone().addScaledVector(ax, -1.6 * r), p.clone().addScaledVector(ax, 1.6 * r), r * 1.12);
      kit.ball(stainlessMat, p.x, p.y, p.z, r * 1.5);
      const top = V3(p.x, p.y + r * 3.4, p.z);
      kit.cyl(stainlessMat, p, top, r * 0.42);
      kit.disc(stainlessMat, V3(p.x, p.y + r * 1.75, p.z), V3(0, 1, 0), r * 0.85, r * 0.22);
      kit.disc(stainlessMat, top, V3(0, 1, 0), r * 0.75, r * 0.2);
      if (type === 'esd') {
        const side = Math.abs(ax.y) > 0.9 ? V3(1, 0, 0) : V3(-ax.z, 0, ax.x);
        const c = V3(p.x, top.y + r * 0.75, p.z);
        kit.box(actuatorRedMat, c.x, c.y, c.z, r * 1.3, r * 1.3, r * 1.3);
        kit.cyl(actuatorRedMat, c, c.clone().addScaledVector(side, r * 3.0), r * 0.75);
        kit.cyl(galvMat, c, c.clone().addScaledVector(side, -r * 1.7), r * 0.5);
        kit.disc(galvMat, c.clone().addScaledVector(side, r * 3.0), side, r * 0.86, r * 0.16);
        kit.box(safetyYellowMat, c.x, c.y + r * 0.85, c.z, r * 0.5, r * 0.4, r * 0.5);
      } else {
        kit.cyl(stainlessMat, top, V3(top.x, top.y + r * 1.0, top.z), r * 0.14);
        kit.ring(actuatorRedMat, V3(top.x, top.y + r * 0.9, top.z), V3(0, 1, 0), r * 1.05);
        [V3(1, 0, 0), V3(0, 0, 1)].forEach(d => kit.cyl(actuatorRedMat,
          V3(top.x, top.y + r * 0.9, top.z).addScaledVector(d, -r), V3(top.x, top.y + r * 0.9, top.z).addScaledVector(d, r), r * 0.06));
      }
    }

    // Insulation jacket straps along a pipe run.
    function addJacketBands(kit, curve, r, spacing) {
      const len = curve.getLength();
      const n = Math.floor(len / spacing);
      for (let i = 1; i < n; i++) {
        const u = i / n;
        kit.disc(stainlessMat, curve.getPointAt(u), curve.getTangentAt(u), r * 1.03, 0.08);
      }
    }

    // Insulated pipe run: smooth tube plus jacket straps.
    function addPipeRun(curve, r, mat, kit, group) {
      const segs = Math.min(1600, Math.max(8, Math.ceil(curve.getLength() / 0.6)));
      const mesh = new THREE.Mesh(new THREE.TubeGeometry(curve, segs, r, 20, false), mat);
      mesh.castShadow = true;
      mesh.receiveShadow = true;
      (group || terminalGroup).add(mesh);
      addJacketBands(kit || siteKit, curve, r, 2.4);
      return mesh;
    }

    // --- LNG carrier hull form (ship-local: x athwart, y above waterline, z bow -150 .. transom +147) ---
    const SHIP_X = -172.0;
    const SHIP_DECK_Y = 15.0;
    const SHIP_FCLE_Y = 18.0;
    const SHIP_FCLE_Z = -134.0;
    const SHIP_KEEL_Y = -11.5;
    const SHIP_TRANSOM_Z = 147.0;
    const clamp01 = v => Math.min(1, Math.max(0, v));
    function shipStemZ(y) { return -144.0 - 7.0 * Math.pow(clamp01(y / SHIP_FCLE_Y), 1.3); }
    function shipHalfBreadth(z, y) {
      const flare = clamp01(y / SHIP_FCLE_Y);
      const u = clamp01((z - shipStemZ(y)) / (66.0 - 26.0 * flare));
      const entrance = 1.0 - Math.pow(1.0 - u, 1.9 + 0.7 * flare);
      const h = clamp01((y - SHIP_KEEL_Y) / (SHIP_FCLE_Y - SHIP_KEEL_Y));
      const runLen = 75.0 - 41.0 * h;
      const w = clamp01((z - (SHIP_TRANSOM_Z - runLen)) / runLen);
      return 23.0 * entrance * (1.0 - (0.97 - 0.77 * Math.pow(h, 0.55)) * Math.pow(w, 2.2));
    }
    function shipDeckY(z) { return z < SHIP_FCLE_Z ? SHIP_FCLE_Y : SHIP_DECK_Y; }
    // World position of the jetty-side fairlead at ship station z.
    function shipChock(z) {
      const y = shipDeckY(z);
      return V3(SHIP_X + shipHalfBreadth(z, y), y + 0.7, z);
    }
"""

SHIP_JS = r"""
    // 2. LNG Carrier — Moss type, 298 x 46 m, berthed alongside the breasting dolphins (jetty side x = -149)
    const shipGroup = new THREE.Group();
    shipGroup.position.set(SHIP_X, 0, 0);
    terminalGroup.add(shipGroup);
    (function buildLngCarrier() {
      const kit = makePartKit(shipGroup);
      const hullPlates = makePlateTexture(4, 5, 26);
      const topsideMat = detailMat(0xe9edf0, 0.42, 0.08, { map: hullPlates, side: THREE.DoubleSide });
      const antifoulMat = detailMat(0x9c2a22, 0.62, 0.03, { map: hullPlates, side: THREE.DoubleSide });
      const bootMat = detailMat(0x123a63, 0.45, 0.05, { side: THREE.DoubleSide });
      const deckMat = detailMat(0x7d4438, 0.8, 0.02, { map: hullPlates, side: THREE.DoubleSide });
      const coverPlates = makePlateTexture(4, 6, 6);
      const coverMat = detailMat(0xf0ece0, 0.42, 0.06, { map: coverPlates });
      const houseMat = detailMat(0xf4f5f4, 0.5, 0.04);
      const boatMat = detailMat(0xf0641e, 0.45, 0.05);
      const funnelBlueMat = detailMat(0x154a7d, 0.45, 0.08);
      const shipRailMat = paintWhiteMat;

      function surface(rows, mat) { // rows: equal-length arrays of points -> smooth quad mesh
        const pos = [], uv = [], idx = [], n = rows[0].length;
        rows.forEach(row => row.forEach(p => { pos.push(p.x, p.y, p.z); uv.push(p.u / 40, p.v / 20); }));
        for (let i = 0; i < rows.length - 1; i++) for (let j = 0; j < n - 1; j++) {
          const a = i * n + j;
          idx.push(a, a + n, a + 1, a + 1, a + n, a + n + 1);
        }
        const g = new THREE.BufferGeometry();
        g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
        g.setAttribute('uv', new THREE.Float32BufferAttribute(uv, 2));
        g.setIndex(idx);
        g.computeVertexNormals();
        const m = new THREE.Mesh(g, mat);
        m.castShadow = true;
        m.receiveShadow = true;
        shipGroup.add(m);
      }
      const stations = [];
      for (let i = 0; i <= 110; i++) stations.push(Math.pow(i / 110, 1.35)); // finer towards the bow
      const zAt = (s, y, zEnd) => shipStemZ(y) + s * (zEnd - shipStemZ(y));

      // === HULL === lofted shell: antifouling, boot-top band, topsides, forecastle and bulwark
      function shell(y0, y1, ny, zEnd, mat) {
        [1, -1].forEach(side => surface(stations.map(s => {
          const row = [];
          for (let j = 0; j <= ny; j++) {
            const y = y0 + (y1 - y0) * j / ny, z = zAt(s, y, zEnd);
            row.push({ x: side * shipHalfBreadth(z, y), y, z, u: z, v: y });
          }
          return row;
        }), mat));
      }
      const keelY = z => SHIP_KEEL_Y + (z > 92 ? 11.0 * Math.pow((z - 92) / 55, 2) : 0);
      [1, -1].forEach(side => surface(stations.map(s => {
        const z = zAt(s, 0, SHIP_TRANSOM_Z), yk = keelY(z), row = [{ x: 0, y: yk, z, u: z, v: yk }];
        for (let j = 0; j <= 12; j++) {
          const y = yk + (2.2 - yk) * Math.pow(j / 12, 1.7), rise = Math.min(2.5, y - yk);
          const bilge = 2.5 - Math.sqrt(6.25 - Math.pow(2.5 - rise, 2));
          row.push({ x: side * Math.max(0, shipHalfBreadth(z, y) - bilge), y, z, u: z, v: y });
        }
        return row;
      }), antifoulMat));
      shell(2.2, 3.0, 1, SHIP_TRANSOM_Z, bootMat);
      shell(3.0, SHIP_DECK_Y, 14, SHIP_TRANSOM_Z, topsideMat);
      shell(SHIP_DECK_Y, SHIP_FCLE_Y, 4, SHIP_FCLE_Z, topsideMat);
      shell(SHIP_FCLE_Y, SHIP_FCLE_Y + 1.2, 1, SHIP_FCLE_Z - 6, topsideMat);
      kit.ball(antifoulMat, 0, -6.5, -145, 2.8, 4.0, 8.0); // bulbous bow

      const across = (y, z) => [-1, 1].map(s => { const x = s * shipHalfBreadth(z, y); return { x, y, z, u: z, v: x }; });
      surface(stations.map(s => across(SHIP_DECK_Y, zAt(s, SHIP_DECK_Y, SHIP_TRANSOM_Z))), deckMat);
      surface(stations.map(s => across(SHIP_FCLE_Y, zAt(s, SHIP_FCLE_Y, SHIP_FCLE_Z))), deckMat);
      const plateRows = (y0, y1) => Array.from({ length: 9 }, (_, i) => across(y0 + (y1 - y0) * i / 8, SHIP_TRANSOM_Z));
      const fcleBulkhead = [];
      [SHIP_DECK_Y, SHIP_FCLE_Y].forEach(y => fcleBulkhead.push(across(y, SHIP_FCLE_Z)));
      surface(plateRows(-0.5, 2.2), antifoulMat);
      surface(plateRows(2.2, 3.0), bootMat);
      surface(plateRows(3.0, SHIP_DECK_Y), topsideMat);
      surface(fcleBulkhead, topsideMat);

      // Side lettering, load line mark and anchors
      const nameCanvas = document.createElement('canvas');
      nameCanvas.width = 512; nameCanvas.height = 128;
      const nctx = nameCanvas.getContext('2d');
      nctx.fillStyle = '#123a63';
      nctx.font = 'bold 128px Arial, Helvetica, sans-serif';
      nctx.textAlign = 'center'; nctx.textBaseline = 'middle';
      nctx.fillText('L N G', 256, 70);
      const nameTex = new THREE.CanvasTexture(nameCanvas);
      nameTex.anisotropy = 8;
      const nameMat = new THREE.MeshStandardMaterial({ map: nameTex, transparent: true, roughness: 0.5, polygonOffset: true, polygonOffsetFactor: -4 });
      [1, -1].forEach(side => {
        const label = new THREE.Mesh(new THREE.PlaneGeometry(40, 10), nameMat);
        label.position.set(side * 23.06, 8.2, -62);
        label.rotation.y = side * Math.PI / 2;
        shipGroup.add(label);
        kit.ring(bootMat, V3(side * 23.02, 5.0, 0), V3(1, 0, 0), 0.7);
        kit.box(bootMat, side * 23.03, 5.0, 0, 0.06, 0.14, 2.2);
        const az = -139.5, ay = 11.5, ax = shipHalfBreadth(az, ay) + 0.2;
        kit.cyl(darkSteelMat, V3(side * (ax - 1.2), ay + 1.8, az), V3(side * ax, ay - 1.6, az), 0.24);
        kit.disc(darkSteelMat, V3(side * (ax - 0.5), ay + 1.6, az), V3(side, 0.35, 0), 1.0, 0.5);
        [-1, 1].forEach(f => kit.beam(darkSteelMat, V3(side * ax, ay - 1.7, az), V3(side * (ax + 0.2), ay - 0.3, az + f * 1.5), 0.45, 0.55));
      });

      // === MOSS SPHERICAL CARGO TANKS === weather covers on skirts, with tank dome, ring walkway and stair
      const R = 19.5, SKIRT_TOP = 19.0, TOP_Y = 40.4;
      const tankZs = [-112, -70, -27, 27, 69];
      coverPlates.repeat.set(9, 3);
      const sphereGeo = new THREE.SphereGeometry(R, 72, 28, 0, Math.PI * 2, 0, Math.PI / 2);
      const skirtGeo = new THREE.CylinderGeometry(R, R + 0.35, SKIRT_TOP - SHIP_DECK_Y, 72, 1, true);
      tankZs.forEach(tz => {
        const cover = new THREE.Mesh(sphereGeo, coverMat);
        cover.position.set(0, SKIRT_TOP, tz);
        const skirt = new THREE.Mesh(skirtGeo, coverMat);
        skirt.position.set(0, (SKIRT_TOP + SHIP_DECK_Y) / 2, tz);
        [cover, skirt].forEach(m => { m.castShadow = m.receiveShadow = true; shipGroup.add(m); });
        // Ring walkway at the equator
        const ringPts = [];
        for (let k = 0; k <= 48; k++) {
          const a = k * Math.PI / 24, rw = R + 1.0;
          ringPts.push(V3(rw * Math.cos(a), SKIRT_TOP, tz + rw * Math.sin(a)));
          if (k) {
            const p = ringPts[k - 1].clone().lerp(ringPts[k], 0.5);
            kit.box(galvMat, p.x * 0.975, SKIRT_TOP, tz + (p.z - tz) * 0.975, 2.75, 0.12, 1.1, -(a - Math.PI / 48) + Math.PI / 2);
          }
        }
        kit.rail(shipRailMat, ringPts, 1.05, 2.7);
        // Stair up the cover on both sides, vents and stiffening collar round the dome
        [1, -1].forEach(side => {
          const l = [], r = [];
          for (let k = 0; k <= 26; k++) {
            const a = k / 26 * 1.36, x = side * (R + 0.15) * Math.cos(a), y = SKIRT_TOP + (R + 0.15) * Math.sin(a);
            l.push(V3(x, y, tz - 0.55)); r.push(V3(x, y, tz + 0.55));
            kit.box(galvMat, x, y, tz, 0.5, 0.1, 1.1);
          }
          kit.rail(shipRailMat, l, 1.0, 2.0);
          kit.rail(shipRailMat, r, 1.0, 2.0);
        });
        kit.cyl(paintWhiteMat, V3(0, 37.9, tz), V3(0, 40.6, tz), 2.5);
        kit.disc(stainlessMat, V3(0, 40.7, tz), V3(0, 1, 0), 2.75, 0.25);
        [[-1.2, -0.9], [1.2, -0.9], [0, 1.2]].forEach(o => {
          kit.cyl(stainlessMat, V3(o[0], 40.7, tz + o[1]), V3(o[0], 41.9, tz + o[1]), 0.28);
          kit.disc(stainlessMat, V3(o[0], 41.9, tz + o[1]), V3(0, 1, 0), 0.45, 0.16);
        });
        // Branches to the liquid and vapour headers, and the tank vent mast
        kit.cyl(claddingMat, V3(-1.2, 41.6, tz - 0.9), V3(-3.4, 41.6, tz - 0.9), 0.28);
        kit.cyl(mlaVaporBandMat, V3(-0.2, 41.6, tz + 1.2), V3(-4.7, 41.6, tz + 1.2), 0.26);
        kit.cyl(paintWhiteMat, V3(0, 40.6, tz + 3.2), V3(0, 49.5, tz + 3.2), 0.32);
        kit.cyl(actuatorRedMat, V3(0, 49.5, tz + 3.2), V3(0, 50.6, tz + 3.2), 0.5);
        kit.cyl(stainlessMat, V3(1.2, 41.6, tz - 0.9), V3(0, 42.6, tz + 3.2), 0.18);
      });

      // Flying passage over the tanks with cargo headers, carried on the covers and on trestles between them
      const passZ0 = tankZs[0] - 4, passZ1 = 93.5;
      kit.box(galvMat, 4.0, TOP_Y, (passZ0 + passZ1) / 2, 1.8, 0.16, passZ1 - passZ0);
      [3.1, 4.9].forEach(x => {
        kit.rail(shipRailMat, [V3(x, TOP_Y, passZ0), V3(x, TOP_Y, passZ1)], 1.05, 2.6);
        kit.beam(paintWhiteMat, V3(x, TOP_Y - 0.4, passZ0), V3(x, TOP_Y - 0.4, passZ1), 0.22, 0.6);
      });
      [[-3.4, 0.42, claddingMat], [-4.7, 0.46, mlaVaporBandMat], [-2.4, 0.16, stainlessMat]].forEach(h => {
        addPipeRun(new THREE.LineCurve3(V3(h[0], TOP_Y + 0.75, passZ0), V3(h[0], TOP_Y + 0.75, 80)), h[1], h[2], kit, shipGroup);
      });
      [-3.0, -5.3].forEach(x => kit.beam(paintWhiteMat, V3(x, TOP_Y - 0.1, passZ0), V3(x, TOP_Y - 0.1, 80), 0.25, 0.5));
      for (let z = passZ0; z <= 80; z += 6) kit.box(paintWhiteMat, -0.4, TOP_Y - 0.35, z, 10.8, 0.22, 0.25);
      tankZs.forEach(tz => [-1, 1].forEach(s => [-4.6, 4.0].forEach(x =>
        kit.cyl(paintWhiteMat, V3(x, SKIRT_TOP + Math.sqrt(R * R - x * x - 36), tz + s * 6), V3(x, TOP_Y - 0.3, tz + s * 6), 0.16))));
      [-91, -48.5, 0, 48, 91].forEach(z => {
        [-4.6, 4.6].forEach(x => kit.cyl(paintWhiteMat, V3(x, SHIP_DECK_Y, z), V3(x, TOP_Y - 0.4, z), 0.28));
        for (let y = SHIP_DECK_Y; y < TOP_Y - 5; y += 5) {
          kit.cyl(paintWhiteMat, V3(-4.6, y, z), V3(4.6, y + 5, z), 0.13);
          kit.cyl(paintWhiteMat, V3(4.6, y, z), V3(-4.6, y + 5, z), 0.13);
          kit.cyl(paintWhiteMat, V3(-4.6, y + 5, z), V3(4.6, y + 5, z), 0.13);
        }
      });

      // === CARGO MANIFOLD (both sides) === presentation flanges, ESD valves, drip tray and crossovers
      const MY = SHIP_MANIFOLD_Y;
      [1, -1].forEach(side => {
        const dripTray = { x: side * 19.6, z: 0 };
        kit.box(stainlessMat, dripTray.x, 16.7, dripTray.z, 4.0, 0.12, 27);
        [-1.95, 1.95].forEach(o => kit.box(stainlessMat, dripTray.x + o, 16.95, 0, 0.1, 0.5, 27));
        [-13.5, 13.5].forEach(z => kit.box(stainlessMat, dripTray.x, 16.95, z, 4.0, 0.5, 0.1));
        for (let z = -13; z <= 13; z += 3.25) [18.0, 21.2].forEach(x => kit.box(paintWhiteMat, side * x, 15.85, z, 0.25, 1.7, 0.25));
        // Operator platform inboard of the tray
        kit.box(galvMat, side * 16.9, 17.2, 0, 1.3, 0.12, 24);
        kit.rail(safetyYellowMat, [V3(side * 16.3, 17.2, -12), V3(side * 16.3, 17.2, 12)], 1.05, 2.0);
        mlaSpecs.forEach(spec => {
          const z = spec.z, mat = spec.isVapor ? mlaVaporBandMat : claddingMat;
          const straight = Math.abs(z) < 5;
          const pts = straight
            ? [V3(side * 20.4, MY, z), V3(0, MY, z)]
            : [V3(side * 20.4, MY, z), V3(side * 15.2, MY, z), V3(side * 15.2, MY, Math.sign(z) * 3.5)];
          addPipeRun(buildRoundedPath(pts, 1.2), 0.42, mat, kit, shipGroup);
          kit.cyl(stainlessMat, V3(side * 19.6, MY, z), V3(side * 20.5, MY, z), 0.4);
          kit.disc(stainlessMat, V3(side * 20.45, MY, z), V3(1, 0, 0), 0.68, 0.16);
          if (side < 0) addFlangePair(kit, V3(-20.6, MY, z), V3(1, 0, 0), 0.45); // blanked on the sea side
          addCryoValve(kit, V3(side * 18.1, MY, z), V3(1, 0, 0), 0.42, 'esd');
          [19.6, 16.6].forEach(x => {
            kit.box(paintWhiteMat, side * x, (MY + 16.4) / 2 - 0.2, z, 0.3, MY - 16.4, 0.7);
          });
          kit.cyl(stainlessMat, V3(side * 19.2, MY, z), V3(side * 19.2, MY + 1.1, z), 0.07); // pressure gauge
          kit.disc(paintWhiteMat, V3(side * 19.2, MY + 1.2, z), V3(1, 0, 0), 0.2, 0.08);
        });
        // Manifold hose crane
        const cx = side * 18.6, cz = 16.6;
        kit.cyl(paintWhiteMat, V3(cx, SHIP_DECK_Y, cz), V3(cx, 25.5, cz), 0.75);
        kit.box(safetyYellowMat, cx, 26.4, cz, 2.2, 1.9, 2.6);
        kit.beam(safetyYellowMat, V3(cx, 27.0, cz), V3(cx, 28.6, cz - 21), 0.8, 0.9);
        kit.cyl(stainlessMat, V3(cx, 25.6, cz - 1.2), V3(cx, 27.4, cz - 8), 0.2);
        kit.cyl(cableMat, V3(cx, 28.4, cz - 20.5), V3(cx, 24.5, cz - 20.5), 0.05);
        kit.box(actuatorRedMat, cx, 24.2, cz - 20.5, 0.4, 0.7, 0.4);
      });
      // Cargo risers from the crossovers up to the headers on the flying passage
      addPipeRun(buildRoundedPath([V3(-3.4, MY, -3.5), V3(-3.4, TOP_Y + 0.75, -3.5)], 1), 0.42, claddingMat, kit, shipGroup);
      addPipeRun(buildRoundedPath([V3(-4.7, MY, 3.5), V3(-4.7, TOP_Y + 0.75, 3.5)], 1), 0.46, mlaVaporBandMat, kit, shipGroup);

      // === BRIDGE / SUPERSTRUCTURE ===
      const tiers = 9, tierH = 3.0, hz0 = 95, hz1 = 121;
      for (let t = 0; t < tiers; t++) {
        const half = t < 2 ? 20.5 : 16.5, y0 = SHIP_DECK_Y + t * tierH;
        kit.box(houseMat, 0, y0 + tierH / 2, (hz0 + hz1) / 2, half * 2, tierH, hz1 - hz0);
        kit.box(houseMat, 0, y0 + tierH, (hz0 + hz1) / 2 + 0.6, half * 2 + 1.6, 0.2, hz1 - hz0 + 1.6);
        if (t >= 1) {
          for (let x = -half + 2; x <= half - 1.9; x += 2.6) {
            kit.box(glassMat, x, y0 + 1.75, hz0 - 0.02, 1.0, 0.95, 0.12);
            if (Math.abs(x) > 8.5) kit.box(glassMat, x, y0 + 1.75, hz1 + 0.02, 1.0, 0.95, 0.12);
          }
          for (let z = hz0 + 2.5; z <= hz1 - 2; z += 3.2) [1, -1].forEach(s => kit.box(glassMat, s * (half + 0.02), y0 + 1.75, z, 0.12, 0.95, 1.0));
        }
        if (t >= 1) [1, -1].forEach(s => {
          const x = s * (half + 0.7);
          if (t !== 2 && t !== 3) kit.rail(shipRailMat, [V3(x, y0 + tierH, hz0), V3(x, y0 + tierH, hz1 + 1.3)], 1.0, 2.6);
        });
      }
      const by = SHIP_DECK_Y + tiers * tierH; // navigation bridge deck
      kit.box(houseMat, 0, by + 0.1, 99.5, 46, 0.3, 7.5);
      [1, -1].forEach(s => {
        kit.rail(shipRailMat, [V3(s * 13.5, by + 0.2, 95.9), V3(s * 22.9, by + 0.2, 95.9), V3(s * 22.9, by + 0.2, 103.1), V3(s * 13.5, by + 0.2, 103.1)], 1.1, 1.6);
        kit.beam(houseMat, V3(s * 16.5, by - 5, 99.5), V3(s * 22, by, 99.5), 0.5, 1.2);
        kit.box(houseMat, s * 21.4, by + 1.3, 99.5, 2.4, 2.4, 2.6);
        kit.box(glassMat, s * 21.4, by + 1.75, 99.5, 2.5, 0.9, 2.7);
        kit.box(s > 0 ? greenLampMat() : actuatorRedMat, s * 22.95, by + 1.0, 98, 0.3, 0.5, 0.7);
      });
      kit.box(houseMat, 0, by + 1.9, 102, 27, 3.6, 14);
      kit.box(glassMat, 0, by + 2.25, 102, 27.12, 1.35, 14.12);
      for (let x = -13.5; x <= 13.51; x += 1.8) kit.box(houseMat, x, by + 2.25, 94.95, 0.16, 1.4, 0.16);
      for (let z = 95; z <= 109.1; z += 2.33) [1, -1].forEach(s => kit.box(houseMat, s * 13.55, by + 2.25, z, 0.16, 1.4, 0.16));
      kit.box(houseMat, 0, by + 3.8, 101.9, 28.4, 0.25, 15.2);
      const ry = by + 3.95;
      kit.rail(shipRailMat, [V3(-13.8, ry, 94.6), V3(13.8, ry, 94.6), V3(13.8, ry, 109), V3(-13.8, ry, 109), V3(-13.8, ry, 94.6)], 1.0, 2.3);
      // Radar mast, scanners, satellite domes and whip aerials
      [[-1.3, 101], [1.3, 101], [0, 103.4]].forEach(p => kit.cyl(paintWhiteMat, V3(p[0], ry, p[1]), V3(p[0] * 0.35, ry + 12, 102), 0.2));
      for (let k = 1; k < 5; k++) kit.box(galvMat, 0, ry + k * 2.6, 101.8, 2.7 - k * 0.4, 0.12, 2.4 - k * 0.35);
      kit.box(paintWhiteMat, 0, ry + 7.8, 99.9, 3.6, 0.3, 0.5);
      kit.box(paintWhiteMat, 0, ry + 11.0, 100.7, 5.4, 0.35, 0.5);
      kit.box(paintWhiteMat, 0, ry + 9.4, 102, 8.5, 0.2, 0.2);
      kit.cyl(paintWhiteMat, V3(0, ry + 12, 102), V3(0, ry + 15, 102), 0.09);
      [[-9.5, 104, 1.3], [9.5, 104, 1.3], [-6, 107, 0.7], [6.5, 98, 0.7]].forEach(p => {
        kit.cyl(paintWhiteMat, V3(p[0], ry, p[1]), V3(p[0], ry + 1.4, p[1]), 0.3);
        kit.ball(paintWhiteMat, p[0], ry + 1.4 + p[2], p[1], p[2]);
      });
      [-12.5, 12.5].forEach(x => kit.cyl(paintWhiteMat, V3(x, ry, 107), V3(x, ry + 8, 107), 0.05));

      // Engine casing, funnel and exhausts
      kit.box(houseMat, 0, 26, 128.5, 17, 22, 15);
      const funnel = new THREE.Mesh(new THREE.CylinderGeometry(4.0, 4.9, 12, 32), funnelBlueMat);
      funnel.scale.set(0.8, 1, 1.25);
      funnel.position.set(0, 43, 129);
      const funnelBand = new THREE.Mesh(new THREE.CylinderGeometry(4.31, 4.52, 2.6, 32), paintWhiteMat);
      funnelBand.scale.copy(funnel.scale);
      funnelBand.position.set(0, 43.6, 129);
      [funnel, funnelBand].forEach(m => { m.castShadow = true; shipGroup.add(m); });
      [[-1.3, 127], [1.3, 127], [-1.1, 130.5], [1.1, 130.5]].forEach(p => kit.cyl(darkSteelMat, V3(p[0], 47, p[1]), V3(p[0], 51, p[1] + 0.5), 0.6));
      for (let y = 20; y < 36; y += 4) [1, -1].forEach(s => kit.box(darkSteelMat, s * 8.55, y, 129, 0.12, 1.8, 5));
      kit.ladder(galvMat, 5.5, 136.2, SHIP_DECK_Y, 37, V3(0, 0, 1));

      // Enclosed lifeboats in davits, provision cranes
      [1, -1].forEach(s => {
        const x = s * 19.6, y = 25.2;
        kit.ball(boatMat, x, y, 108, 1.7, 1.45, 5.0);
        kit.box(boatMat, x, y + 1.2, 109.5, 1.9, 1.0, 3.4);
        kit.box(glassMat, x, y + 1.3, 107.75, 1.6, 0.5, 0.15);
        [104.8, 111.2].forEach(z => {
          kit.beam(paintWhiteMat, V3(s * 17.2, 21.2, z), V3(s * 17.6, 28.6, z), 0.45, 0.55);
          kit.beam(paintWhiteMat, V3(s * 17.6, 28.6, z), V3(s * 20.2, 28.2, z), 0.4, 0.5);
          kit.cyl(cableMat, V3(x, 28.2, z), V3(x, y + 1, z), 0.05);
        });
        kit.cyl(paintWhiteMat, V3(s * 13.5, SHIP_DECK_Y, 131), V3(s * 13.5, 27, 131), 0.6);
        kit.beam(paintWhiteMat, V3(s * 13.5, 26.6, 131), V3(s * 13.5, 31, 142), 0.6, 0.7);
      });

      // === DECK FITTINGS === rails, fire main, fire monitors, winches, bollards and fairleads
      [1, -1].forEach(side => {
        const edge = [];
        for (let z = SHIP_FCLE_Z; z <= SHIP_TRANSOM_Z; z += 7) edge.push(V3(side * (shipHalfBreadth(z, SHIP_DECK_Y) - 0.15), SHIP_DECK_Y, z));
        kit.rail(shipRailMat, edge, 1.15, 1.75);
        const fire = [];
        for (let z = -118; z <= 92; z += 15) fire.push(V3(side * (shipHalfBreadth(z, SHIP_DECK_Y) - 1.1), 15.55, z));
        for (let i = 0; i < fire.length - 1; i++) kit.cyl(actuatorRedMat, fire[i], fire[i + 1], 0.17);
        fire.forEach(p => {
          kit.cyl(actuatorRedMat, V3(p.x, 15, p.z), V3(p.x, 16.9, p.z), 0.13);
          kit.cyl(actuatorRedMat, V3(p.x - side * 0.5, 16.9, p.z), V3(p.x + side * 0.9, 17.4, p.z), 0.15);
        });
      });
      kit.rail(shipRailMat, [V3(-shipHalfBreadth(146.8, 15), 15, 146.8), V3(shipHalfBreadth(146.8, 15), 15, 146.8)], 1.15, 1.75);
      kit.rail(shipRailMat, across(SHIP_FCLE_Y, SHIP_FCLE_Z).map(p => V3(p.x, p.y, p.z)), 1.15, 1.75);

      function winch(x, y, z) {
        kit.box(darkSteelMat, x, y + 0.25, z, 5.4, 0.4, 2.2);
        kit.cyl(armBlueMat, V3(x - 2.0, y + 1.3, z), V3(x + 1.6, y + 1.3, z), 0.6);
        [-2.0, -0.3, 1.6].forEach(o => kit.disc(armBlueMat, V3(x + o, y + 1.3, z), V3(1, 0, 0), 1.05, 0.14));
        kit.cyl(hawserMat, V3(x - 1.9, y + 1.3, z), V3(x - 0.4, y + 1.3, z), 0.85);
        kit.cyl(hawserMat, V3(x - 0.2, y + 1.3, z), V3(x + 1.5, y + 1.3, z), 0.85);
        kit.box(galvMat, x + 2.4, y + 1.0, z, 0.9, 1.3, 1.3);
      }
      [[-5.5, -138], [5.5, -138], [0, -142.5]].forEach(p => winch(p[0], SHIP_FCLE_Y, p[1]));
      [[-10, 139], [10, 139], [-4, 143], [5, 143]].forEach(p => winch(p[0], SHIP_DECK_Y, p[1]));
      kit.cyl(paintWhiteMat, V3(0, SHIP_FCLE_Y, -135.5), V3(0, 32, -135.5), 0.4);
      kit.box(paintWhiteMat, 0, 29.5, -135.5, 4.2, 0.2, 0.2);
      kit.ladder(galvMat, 0, -135.0, SHIP_FCLE_Y, 30, V3(0, 0, 1));
      mooringChockZs.forEach(z => {
        const c = shipChock(z), x = c.x - SHIP_X, y = shipDeckY(z);
        [1, -1].forEach(side => {
          kit.box(darkSteelMat, side * x, y + 0.7, z, 0.6, 1.0, 1.6);
          kit.cyl(darkSteelMat, V3(side * (x - 2.4), y, z - 0.6), V3(side * (x - 2.4), y + 1.3, z - 0.6), 0.36);
          kit.cyl(darkSteelMat, V3(side * (x - 2.4), y, z + 0.6), V3(side * (x - 2.4), y + 1.3, z + 0.6), 0.36);
        });
      });
      kit.flush();
      function greenLampMat() { return detailMat(0x1c8f4a, 0.4, 0.1); }
    })();
"""

ARMS_JS = r"""
    // Double-counterweighted pantograph marine loading arms (FMC Chiksan / JLA type),
    // joining the LUP standposts (x = -131) to the ship's manifold flanges.
    const mlaVaporBandMat = detailMat(0x7cc4e4, 0.36, 0.35);
    const mlaLiquidBandMat = detailMat(0x0b6fb0, 0.4, 0.15);
    const ARM_STAND_X = -131.0;
    const SHIP_MANIFOLD_Y = 18.9;
    const SHIP_FLANGE_X = SHIP_X + 20.55;
    const mlaSpecs = [
      { code: "MLA-1 (Sıvı LNG)", z: -10.5, isVapor: false },
      { code: "MLA-2 (Sıvı LNG)", z:  -3.5, isVapor: false },
      { code: "MLA-3 (BOG Buhar Dönüş)", z:   3.5, isVapor: true  },
      { code: "MLA-4 (Hibrit / Sirkülasyon)", z:  10.5, isVapor: false }
    ];

    function createFMCLoadingArm(spec) {
      const kit = siteKit;
      const z = spec.z, deckY = 13.5;
      const serviceMat = spec.isVapor ? mlaVaporBandMat : mlaLiquidBandMat;
      const at = (p, dz) => V3(p.x, p.y, z + dz);
      const trunnion = V3(ARM_STAND_X, 26.0, z);
      const apex = V3(-140.0, 36.0, z);
      const dropTop = V3(-149.3, 22.9, z);
      const Z_AXIS = V3(0, 0, 1);
      const inDir = apex.clone().sub(trunnion).normalize();
      const outDir = dropTop.clone().sub(apex).normalize();
      const pipeR = 0.4, inZ = 1.25, sheaveZ = -1.35;

      // 1. Standpost: anchor-bolted base, gussets, tapered riser column, service band
      kit.disc(darkSteelMat, V3(ARM_STAND_X, deckY + 0.12, z), V3(0, 1, 0), 1.75, 0.24);
      for (let k = 0; k < 12; k++) {
        const a = k * Math.PI / 6;
        kit.cyl(galvMat, V3(ARM_STAND_X + 1.5 * Math.cos(a), deckY + 0.2, z + 1.5 * Math.sin(a)), V3(ARM_STAND_X + 1.5 * Math.cos(a), deckY + 0.55, z + 1.5 * Math.sin(a)), 0.08);
        if (k % 2) kit.box(paintWhiteMat, ARM_STAND_X + 1.1 * Math.cos(a), deckY + 0.7, z + 1.1 * Math.sin(a), 0.75, 1.1, 0.08, -a);
      }
      kit.cyl(paintWhiteMat, V3(ARM_STAND_X, deckY, z), V3(ARM_STAND_X, 24.9, z), 0.82);
      kit.disc(serviceMat, V3(ARM_STAND_X, 19.2, z), V3(0, 1, 0), 0.85, 1.1);
      kit.cyl(stainlessMat, V3(ARM_STAND_X, 24.9, z), V3(ARM_STAND_X, 25.3, z), 0.98); // slewing swivel
      kit.box(armBlueMat, ARM_STAND_X, 25.65, z, 1.5, 0.7, 1.7);
      kit.cyl(galvMat, V3(ARM_STAND_X + 0.9, 24.4, z + 0.9), V3(ARM_STAND_X + 0.9, 25.2, z - 1.1), 0.14);

      // Service platform and caged ladder
      kit.box(galvMat, ARM_STAND_X, 23.4, z, 3.4, 0.14, 3.6);
      const c = [[-1.7, -1.8], [1.7, -1.8], [1.7, 1.8], [-1.7, 1.8], [-1.7, -1.8]].map(p => V3(ARM_STAND_X + p[0], 23.45, z + p[1]));
      kit.rail(safetyYellowMat, c, 1.1, 1.7);
      [[-1, -1], [1, -1], [1, 1], [-1, 1]].forEach(s => kit.beam(galvMat, V3(ARM_STAND_X + s[0] * 0.55, 21.8, z + s[1] * 0.55), V3(ARM_STAND_X + s[0] * 1.5, 23.35, z + s[1] * 1.6), 0.13, 0.13));
      kit.ladder(safetyYellowMat, ARM_STAND_X + 1.15, z, deckY, 24.5, V3(1, 0, 0));

      // 2. One continuous product line: standpost -> trunnion elbows -> inboard -> apex elbows -> outboard -> drop leg
      const productLine = buildRoundedPath([
        V3(ARM_STAND_X, 24.9, z), at(trunnion, 0), at(trunnion, inZ), at(apex, inZ), at(apex, 0), dropTop, V3(dropTop.x, 21.6, z)
      ], 0.75);
      addPipeRun(productLine, pipeR, spec.isVapor ? mlaVaporBandMat : claddingMat, kit);
      // Swivel joints on the trunnion and apex axes
      [trunnion, apex].forEach(p => {
        kit.disc(stainlessMat, at(p, inZ / 2), Z_AXIS, 0.62, 0.36);
        [-0.24, 0.24].forEach(o => kit.disc(darkSteelMat, at(p, inZ / 2 + o), Z_AXIS, 0.68, 0.07));
      });
      const band = (a, b, f, dz) => kit.disc(serviceMat, at(a.clone().lerp(b, f), dz), b.clone().sub(a), pipeR * 1.07, 0.9);
      band(trunnion, apex, 0.55, inZ);
      band(apex, dropTop, 0.5, 0);

      // 3. Structure: twin inboard booms with lacing, trussed outboard support
      const boomZ = [-0.35, -0.95];
      boomZ.forEach(dz => kit.beam(armBlueMat, at(trunnion, dz), at(apex, dz), 0.42, 0.22));
      kit.cyl(armBlueMat, at(trunnion, -1.6), at(trunnion, 1.7), 0.3);
      kit.cyl(armBlueMat, at(apex, -1.6), at(apex, 1.7), 0.26);
      for (let k = 1; k < 8; k++) {
        const p = trunnion.clone().lerp(apex, k / 8), q = trunnion.clone().lerp(apex, (k + 1) / 8);
        kit.cyl(armBlueMat, at(p, boomZ[0]), at(q, boomZ[1]), 0.07);
        if (k % 2) kit.beam(armBlueMat, at(p, boomZ[0]), at(p, inZ), 0.16, 0.16); // pipe hanger
      }
      const outNormal = V3(-outDir.y, outDir.x, 0);
      if (outNormal.y < 0) outNormal.negate();
      const outAt = (f, h) => apex.clone().lerp(dropTop, f).addScaledVector(outNormal, h);
      kit.cyl(armBlueMat, outAt(0.0, 0.55), outAt(0.42, 1.35), 0.12);
      kit.cyl(armBlueMat, outAt(0.42, 1.35), outAt(0.93, 0.45), 0.12);
      [0.14, 0.28, 0.42, 0.58, 0.75].forEach(f => kit.cyl(armBlueMat, outAt(f, 0.2), outAt(f, f <= 0.42 ? 0.55 + 0.8 * f / 0.42 : 1.35 - 0.9 * (f - 0.42) / 0.51), 0.08));

      // 4. Pantograph: spoked sheaves joined by paired cables
      function sheave(p, r) {
        const s = at(p, sheaveZ);
        kit.ring(armBlueMat, s, Z_AXIS, r);
        kit.ring(armBlueMat, s, Z_AXIS, r * 0.93);
        kit.disc(darkSteelMat, s, Z_AXIS, r * 0.22, 0.4);
        for (let k = 0; k < 6; k++) {
          const a = k * Math.PI / 3;
          kit.beam(armBlueMat, s, V3(s.x + r * 0.95 * Math.cos(a), s.y + r * 0.95 * Math.sin(a), s.z), 0.16, 0.1);
        }
      }
      const mainSheave = { p: trunnion, r: 1.5 }, apexSheave = { p: apex, r: 1.5 };
      [mainSheave, apexSheave].forEach(s => sheave(s.p, s.r));
      const n = V3(-inDir.y, inDir.x, 0).multiplyScalar(1.5);
      [1, -1].forEach(s => [-0.05, 0.05].forEach(o => kit.cyl(cableMat,
        at(trunnion.clone().addScaledVector(n, s), sheaveZ + o), at(apex.clone().addScaledVector(n, s), sheaveZ + o), 0.035)));

      // 5. Counterweights: primary opposes the inboard arm, secondary stays parallel to the outboard arm
      function counterweight(dir, len, dzs, w, plates) {
        const end = trunnion.clone().addScaledVector(dir, len);
        dzs.forEach(dz => kit.beam(armBlueMat, at(trunnion, dz), at(end, dz), 0.42, 0.2));
        const mid = (dzs[0] + dzs[dzs.length - 1]) / 2;
        for (let k = 0; k < plates; k++) {
          const p = trunnion.clone().addScaledVector(dir, len - 0.2 - k * 0.34);
          kit.beam(k % 3 === 2 ? darkSteelMat : safetyYellowMat, at(p, mid - w / 2), at(p, mid + w / 2), 0.3, 1.9);
        }
        [-0.55, 0.55].forEach(o => {
          const side = V3(-dir.y, dir.x, 0).multiplyScalar(o);
          kit.cyl(galvMat, at(end.clone().add(side), mid), at(end.clone().add(side).addScaledVector(dir, -0.34 * plates - 0.4), mid), 0.07);
        });
      }
      const primaryCW = { dir: inDir.clone().negate(), len: 5.6 };
      const secondaryCW = { dir: outDir.clone().negate(), len: 4.8 };
      counterweight(primaryCW.dir, primaryCW.len, [-0.95, -0.35], 2.0, 7);
      counterweight(secondaryCW.dir, secondaryCW.len, [sheaveZ - 0.35], 1.0, 5);

      // 6. Hydraulics: luffing cylinder, outboard cylinder and hose runs
      const luffFoot = V3(ARM_STAND_X - 0.75, 24.0, z - 0.65), luffHead = at(trunnion.clone().lerp(apex, 0.24), -0.65);
      kit.cyl(darkSteelMat, luffFoot, luffFoot.clone().lerp(luffHead, 0.6), 0.2);
      kit.cyl(stainlessMat, luffFoot, luffHead, 0.1);
      const outHead = at(trunnion.clone().addScaledVector(n, 0.9), sheaveZ + 0.3), outFoot = at(trunnion.clone().lerp(apex, 0.4), sheaveZ + 0.35);
      kit.cyl(darkSteelMat, outFoot, outFoot.clone().lerp(outHead, 0.6), 0.16);
      kit.cyl(stainlessMat, outFoot, outHead, 0.08);
      [0.62, 0.74].forEach(o => {
        const hose = buildRoundedPath([
          V3(ARM_STAND_X - 0.86, deckY + 0.4, z + o - 0.7), V3(ARM_STAND_X - 0.86, 24.6, z + o - 0.7), at(trunnion, o - 0.8), at(apex.clone().addScaledVector(outNormal, 0.5), o - 0.8),
          outAt(0.95, 0.5).add(V3(0, 0, o - 0.7)), V3(dropTop.x + 0.6, 20.8, z + o - 0.7)
        ], 0.6);
        terminalGroup.add(new THREE.Mesh(new THREE.TubeGeometry(hose, 90, 0.05, 6, false), cableMat));
      });

      // 7. Triple swivel assembly, emergency release (PERC) between two ball valves, and QCDC on the ship flange
      const DY = V3(0, 1, 0), DX = V3(1, 0, 0);
      const dx = dropTop.x, my = SHIP_MANIFOLD_Y;
      kit.disc(stainlessMat, V3(dx, 22.25, z), DY, 0.62, 0.32);
      kit.cyl(stainlessMat, V3(dx, 21.9, z), V3(dx, my + 0.6, z), 0.36);
      [21.45, 20.25].forEach(y => {
        kit.ball(stainlessMat, dx, y, z, 0.56, 0.5, 0.56);
        [-0.42, 0.42].forEach(o => kit.disc(stainlessMat, V3(dx, y + o, z), DY, 0.58, 0.1));
        kit.cyl(galvMat, V3(dx, y, z + 0.4), V3(dx, y, z + 1.0), 0.13);
      });
      const percCollar = V3(dx, 20.85, z);
      kit.disc(actuatorRedMat, percCollar, DY, 0.7, 0.3);
      kit.cyl(actuatorRedMat, V3(dx + 0.75, 20.2, z), V3(dx + 0.75, 21.6, z), 0.17);
      kit.box(actuatorRedMat, dx, 20.85, z + 0.95, 0.34, 1.5, 0.28);
      kit.disc(stainlessMat, V3(dx, my + 0.95, z), DY, 0.58, 0.3);
      const boot = buildRoundedPath([V3(dx, my + 1.0, z), V3(dx, my, z), V3(SHIP_FLANGE_X + 0.75, my, z)], 0.7);
      const bootMesh = new THREE.Mesh(new THREE.TubeGeometry(boot, 24, 0.36, 18, false), stainlessMat);
      bootMesh.castShadow = true;
      terminalGroup.add(bootMesh);
      kit.disc(stainlessMat, V3(SHIP_FLANGE_X + 0.95, my, z), DX, 0.54, 0.24);
      kit.disc(safetyYellowMat, V3(SHIP_FLANGE_X + 0.45, my, z), DX, 0.72, 0.42);
      for (let k = 0; k < 6; k++) { // hydraulic claws gripping the ship flange
        const a = k * Math.PI / 3 + 0.3, qcdcClaw = V3(SHIP_FLANGE_X + 0.2, my + 0.8 * Math.sin(a), z + 0.8 * Math.cos(a));
        kit.beam(darkSteelMat, V3(qcdcClaw.x + 0.65, qcdcClaw.y, qcdcClaw.z), V3(qcdcClaw.x - 0.35, qcdcClaw.y, qcdcClaw.z), 0.16, 0.2);
      }
      kit.cyl(galvMat, V3(SHIP_FLANGE_X + 0.8, my - 0.3, z), V3(SHIP_FLANGE_X + 0.8, 16.8, z), 0.1); // jack support
      kit.disc(galvMat, V3(SHIP_FLANGE_X + 0.8, 16.82, z), DY, 0.32, 0.08);
    }
    mlaSpecs.forEach(spec => createFMCLoadingArm(spec));
"""

# Needs the pipe curves, so it is spliced in after them.
JETTY_PIPING_JS = r"""
    // Jetty-head piping between the loading arms and the trestle, and the operator tower
    (function buildShipManifoldAndLUPControlTower() {
      const kit = siteKit, X = V3(1, 0, 0), deckY = 13.5;
      const armR = 0.42, headerR = Math.max(0.5, mainRadius * 0.95);
      const post = (x, z, yTop, w) => {
        kit.box(galvMat, x, (deckY + yTop) / 2, z, w, yTop - deckY, w);
        kit.box(galvMat, x, deckY + 0.05, z, w * 2.4, 0.1, w * 2.4);
      };
      mlaSpecs.forEach(spec => {
        const z = spec.z;
        if (!spec.isVapor) addPipeRun(new THREE.LineCurve3(V3(ARM_STAND_X, MAIN_Y, z), V3(PIPE_START_X, MAIN_Y, z)), armR, claddingMat, kit);
        addFlangePair(kit, V3(ARM_STAND_X + 1.25, MAIN_Y, z), X, armR);
        addCryoValve(kit, V3(ARM_STAND_X + 3.0, MAIN_Y, z), X, armR, 'esd');
        if (!spec.isVapor) addCryoValve(kit, V3(ARM_STAND_X + 6.2, MAIN_Y, z), X, armR, 'hand');
        post(ARM_STAND_X + 4.6, z, MAIN_Y - armR, 0.3);
      });
      // Liquid collection header feeding the unloading line; the return line ties in through its own valve
      const header = new THREE.LineCurve3(V3(PIPE_START_X, MAIN_Y, -12.2), V3(PIPE_START_X, MAIN_Y, 12.2));
      addPipeRun(header, headerR, claddingMat, kit);
      [-12.2, 12.2].forEach(z => {
        kit.ball(claddingMat, PIPE_START_X, MAIN_Y, z, headerR, headerR, headerR * 0.6);
      });
      [-11.6, -7, 0, 7, 11.6].forEach(z => post(PIPE_START_X, z, MAIN_Y - headerR, 0.36));
      addCryoValve(kit, V3(-113, MAIN_Y, MAIN_Z), X, mainRadius, 'esd');
      addCryoValve(kit, V3(-117, RET_Y, RET_Z), X, retRadius, 'esd');
      addCryoValve(kit, V3(-109.5, RET_Y, RET_Z), X, retRadius, 'hand');
      addCryoValve(kit, V3(-111, BOG_Y, 0), X, bogRadius, 'esd');

      // Operator tower: braced legs, stair ladder, glazed control cabin
      const tx = -112.0, tz = -16.5, topY = 27.0;
      const legs = [[-2.2, -2.2], [2.2, -2.2], [2.2, 2.2], [-2.2, 2.2]].map(p => [tx + p[0], tz + p[1]]);
      legs.forEach((p, i) => {
        const q = legs[(i + 1) % 4];
        kit.box(paintWhiteMat, p[0], (deckY + topY) / 2, p[1], 0.35, topY - deckY, 0.35);
        for (let y = deckY; y < topY - 1; y += 4.5) {
          kit.cyl(paintWhiteMat, V3(p[0], y, p[1]), V3(q[0], y + 4.5, q[1]), 0.1);
          kit.cyl(paintWhiteMat, V3(p[0], y + 4.5, p[1]), V3(q[0], y + 4.5, q[1]), 0.1);
        }
      });
      kit.ladder(safetyYellowMat, tx + 2.5, tz, deckY, topY + 1, V3(1, 0, 0));
      kit.box(galvMat, tx, topY, tz, 8.0, 0.2, 8.0);
      kit.rail(safetyYellowMat, [[-4, -4], [4, -4], [4, 4], [-4, 4], [-4, -4]].map(p => V3(tx + p[0], topY + 0.1, tz + p[1])), 1.1, 1.6);
      kit.box(paintWhiteMat, tx, topY + 1.7, tz, 5.6, 3.2, 5.6);
      kit.box(glassMat, tx, topY + 2.1, tz, 5.7, 1.3, 5.7);
      [-1, 0, 1].forEach(k => [-1, 1].forEach(s => {
        kit.box(paintWhiteMat, tx + k * 1.4, topY + 2.1, tz + s * 2.84, 0.14, 1.35, 0.08);
        kit.box(paintWhiteMat, tx + s * 2.84, topY + 2.1, tz + k * 1.4, 0.08, 1.35, 0.14);
      }));
      kit.box(darkSteelMat, tx, topY + 3.4, tz, 6.4, 0.22, 6.4);

      // Hydraulic power unit for the arms: reservoir, pump motors, accumulators
      kit.box(armBlueMat, -112, 14.7, 15, 4.2, 2.2, 2.6);
      kit.box(galvMat, -112, 13.6, 15, 5.2, 0.2, 6);
      [-1.2, 1.2].forEach(o => kit.cyl(darkSteelMat, V3(-112 + o - 0.7, 14.3, 17.2), V3(-112 + o + 0.7, 14.3, 17.2), 0.4));
      for (let k = 0; k < 5; k++) kit.cyl(actuatorRedMat, V3(-113.6 + k * 0.8, 13.7, 12.9), V3(-113.6 + k * 0.8, 15.9, 12.9), 0.24);
    })();

    // Pipe supports, loop fittings and thermal relief valves along the transfer route
    (function buildRouteSupports() {
      const kit = siteKit, UP = V3(0, 1, 0), omegaDeckY = 12.5;
      const lines = [[mainCurve, mainRadius], [recircCurve, retRadius]];
      lines.forEach(([curve, r]) => {
        const len = curve.getLength(), n = Math.floor(len / 5);
        for (let i = 1; i < n; i++) {
          const p = curve.getPointAt(i / n), t = curve.getTangentAt(i / n);
          const yaw = Math.atan2(t.x, t.z), bottom = PIPE_BOP;
          const onLup = p.x < RACK_X0, onRack = !onLup && Math.abs(p.z) < 4.6;
          const base = onLup ? 13.5 : (onRack ? RACK_TOP_Y : omegaDeckY);
          // Cryogenic saddle: shoe plate, web and clamp round the insulation
          kit.box(galvMat, p.x, bottom - 0.03, p.z, r * 1.5, 0.12, 0.9, yaw);
          kit.box(galvMat, p.x, (bottom + base) / 2, p.z, 0.16, bottom - base, 0.8, yaw);
          kit.disc(darkSteelMat, p, t, r * 1.06, 0.28);
          if (!onRack && !onLup) { // loop legs stand on portal frames on the omega dolphin
            const side = V3(t.z, 0, -t.x);
            [-1, 1].forEach(s => {
              const q = p.clone().addScaledVector(side, s * (r + 0.35));
              kit.box(galvMat, q.x, (base + bottom) / 2, q.z, 0.24, bottom - base, 0.24, yaw);
              kit.box(galvMat, q.x, base + 0.05, q.z, 0.6, 0.1, 0.6, yaw);
            });
            kit.box(galvMat, p.x, bottom - 0.2, p.z, r * 2 + 1.1, 0.22, 0.26, yaw);
          }
        }
      });
      omegaCenters.forEach((cx, k) => {
        // Relief valve on the loop crown with isolation valve and vent stack
        const z = MAIN_Z + LOOP_EXT, top = MAIN_Y + mainRadius;
        kit.cyl(stainlessMat, V3(cx, MAIN_Y, z), V3(cx, top + 1.1, z), 0.14);
        kit.disc(stainlessMat, V3(cx, top + 0.45, z), UP, 0.3, 0.14);
        kit.box(actuatorRedMat, cx, top + 1.5, z, 0.5, 0.8, 0.5);
        kit.cyl(actuatorRedMat, V3(cx, top + 1.8, z), V3(cx, top + 2.8, z), 0.2);
        const vent = buildRoundedPath([V3(cx, top + 1.5, z), V3(cx + 1.6, top + 1.5, z), V3(cx + 1.6, top + 6, z)], 0.5);
        const ventMesh = new THREE.Mesh(new THREE.TubeGeometry(vent, 24, 0.13, 10, false), stainlessMat);
        ventMesh.castShadow = true;
        terminalGroup.add(ventMesh);
        // Block valve on the trestle just before each loop
        addCryoValve(kit, V3(omegaStarts[k] - 5, MAIN_Y, MAIN_Z), V3(1, 0, 0), mainRadius, 'hand');
        addCryoValve(kit, V3(omegaStarts[k] - 5, RET_Y, RET_Z), V3(1, 0, 0), retRadius, 'hand');
      });
    })();
    siteKit.flush();
"""

# Steel trestle carrying the pipes from the jetty head to shore.
TRESTLE_JS = r"""
    // Pipe rack under the transfer route: piled bents, trussed girders and sleepers
    (function buildPipeRack() {
      const kit = siteKit, yG = RACK_TOP_Y - 0.55, yB = yG - 2.2;
      const len = ROUTE_END - RACK_X0;
      [-3.9, 4.3].forEach(z => {
        kit.beam(galvMat, V3(RACK_X0, yG, z), V3(ROUTE_END, yG, z), 0.4, 0.5);
        kit.beam(galvMat, V3(RACK_X0, yB, z), V3(ROUTE_END, yB, z), 0.35, 0.35);
        const nb = Math.max(2, Math.round(len / 5));
        for (let i = 0; i < nb; i++) {
          const x0 = RACK_X0 + len * i / nb, x1 = RACK_X0 + len * (i + 1) / nb, up = i % 2 === 0;
          kit.beam(galvMat, V3(x0, up ? yB : yG, z), V3(x1, up ? yG : yB, z), 0.18, 0.18);
          kit.beam(galvMat, V3(x1, yB, z), V3(x1, yG, z), 0.16, 0.16);
        }
      });
      for (let x = RACK_X0 + 1; x <= ROUTE_END; x += 5) kit.box(galvMat, x, RACK_TOP_Y - 0.15, 0.2, 0.35, 0.3, 9.4);
      const nBents = Math.max(2, Math.round(len / 20));
      for (let i = 0; i <= nBents; i++) {
        const x = RACK_X0 + 2 + (len - 4) * i / nBents;
        kit.box(concreteMat, x, yB - 0.8, 0.2, 1.8, 1.3, 11);
        [-3.4, 3.8].forEach(z => {
          kit.cyl(darkSteelMat, V3(x, yB - 1.4, z), V3(x, -14, z + Math.sign(z) * 2.2), 0.55);
          kit.cyl(galvMat, V3(x, 2.6, z + Math.sign(z) * 1.0), V3(x, -1.0, z + Math.sign(z) * 1.3), 0.62); // splash-zone sleeve
        });
        // Goalpost carrying the vapour line above the liquid lines
        [-1.6, 1.6].forEach(z => kit.box(galvMat, x, (RACK_TOP_Y + BOG_Y - bogRadius) / 2, z, 0.26, BOG_Y - bogRadius - RACK_TOP_Y, 0.26));
        kit.box(galvMat, x, BOG_Y - bogRadius - 0.14, 0, 0.3, 0.28, 3.7);
      }
    })();
"""
