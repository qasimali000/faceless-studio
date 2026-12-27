// React Three Rapier sample: one bad skill knocks over everything it can touch.
import React, { Suspense, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { useThree } from "@react-three/fiber";
import { CuboidCollider, Physics, RigidBody, useRapier } from "@react-three/rapier";
import { ThreeCanvas } from "@remotion/three";
import { AbsoluteFill, continueRender, delayRender, interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import * as THREE from "three";

const BEAT = 60 / 123, HZ = 240, LAUNCH = BEAT * 4 - 0.27;
const NAMES = ["Email", "Files", "Photos", "Bank", "Chats", "Keys", "Camera", "Notes", "Calls", "Maps", "Cloud", "Code"];
const COLORS = ["#ffd23f", "#3ddc97", "#4cc9f0", "#ffffff"];
const BLOCKS = Array.from({ length: 18 }, (_, i) => {
  const row = Math.floor(i / 3), odd = row % 2;
  return { name: NAMES[i % NAMES.length], color: COLORS[(i + row) % 4], at: [((i % 3) - 1) * 1.92 + (odd ? 0.32 : -0.32), 0.4 + row * 0.8, 0] };
});

function sign(text, bg, ink, w, h, size) {
  const canvas = document.createElement("canvas");
  canvas.width = w; canvas.height = h;
  const g = canvas.getContext("2d");
  g.fillStyle = bg; g.fillRect(0, 0, w, h);
  g.fillStyle = ink; g.font = `800 ${size}px 'Avenir Next', sans-serif`; g.textAlign = "center"; g.textBaseline = "middle";
  text.split("\n").forEach((line, i, all) => g.fillText(line, w / 2, h / 2 + (i - (all.length - 1) / 2) * size * 1.05));
  const map = new THREE.CanvasTexture(canvas);
  map.colorSpace = THREE.SRGBColorSpace; map.anisotropy = 8;
  return map;
}

const Block = ({ name, color, at }) => {
  const map = useMemo(() => sign(name, color, "#101529", 512, 214, 118), [name, color]);
  return (
    <RigidBody position={at} colliders="cuboid" density={0.5} friction={0.7} restitution={0.12}>
      <mesh castShadow receiveShadow>
        <boxGeometry args={[1.9, 0.79, 1]} />
        {[0, 1, 2, 3, 4, 5].map((i) => (
          <meshStandardMaterial key={i} attach={`material-${i}`} color={i > 3 ? "#fff" : color} map={i > 3 ? map : null} roughness={0.55} />
        ))}
      </mesh>
    </RigidBody>
  );
};

/** How far the physics clock has run by second `t`: real time, then slow motion through the crash. */
const simTime = (t) => {
  const hit = BEAT * 4, slow = BEAT * 7.5;
  if (t < hit) return t;
  if (t < slow) return hit + (t - hit) * 0.2;
  return hit + (slow - hit) * 0.2 + (t - slow);
};

const World = ({ onReady }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const { step } = useRapier();
  const { advance, camera } = useThree();
  const ball = useRef(null), done = useRef(0);
  const [up, setUp] = useState(false);
  const map = useMemo(() => sign("FREE\nSKILL", "#ff3047", "#ffffff", 1024, 512, 96), []);
  useEffect(() => {
    const id = setTimeout(() => setUp(true), 400);
    return () => clearTimeout(id);
  }, []);
  useLayoutEffect(() => {
    if (!up) return;
    const t = frame / fps, want = Math.round(simTime(t) * HZ);
    for (; done.current < want; done.current += 1) {
      if (done.current === Math.round(LAUNCH * HZ)) {
        ball.current.setTranslation({ x: -1.6, y: 3, z: 9 }, true);
        ball.current.setLinvel({ x: 5, y: -0.4, z: -31 }, true);
        ball.current.setGravityScale(1, true);
      }
      step(1 / HZ);
    }
    const shake = t > BEAT * 4 ? Math.exp(-(t - BEAT * 4) * 6) * 0.22 : 0;
    const drift = interpolate(t, [0, 6], [0, 1]);
    camera.position.set(-2.4 + drift * 3.6 + Math.sin(frame * 2.3) * shake, 4.4 + Math.cos(frame * 3.1) * shake, 19 - drift * 1.2);
    camera.lookAt(0, 3.1, 0);
    advance(performance.now());
    onReady();
  }, [frame, up]);
  return (
    <>
      {BLOCKS.map((b, i) => <Block key={i} {...b} />)}
      <RigidBody ref={ball} position={[0, 60, 30]} gravityScale={0} colliders="ball" density={3.2} restitution={0.2}>
        <mesh castShadow rotation={[0, -Math.PI / 2, 0]}>
          <sphereGeometry args={[1.05, 48, 32]} />
          <meshStandardMaterial map={map} roughness={0.3} />
        </mesh>
      </RigidBody>
      <RigidBody type="fixed" colliders={false}>
        <CuboidCollider args={[40, 0.5, 40]} position={[0, -0.5, 0]} />
        <mesh rotation={[-Math.PI / 2, 0, 0]} receiveShadow>
          <planeGeometry args={[80, 80]} />
          <meshStandardMaterial color="#3b2a9c" roughness={0.9} />
        </mesh>
      </RigidBody>
    </>
  );
};

const Line = ({ at, y, color, children }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const k = spring({ frame: frame - Math.round(at * fps), fps, config: { damping: 12, stiffness: 190 } });
  return (
    <div style={{ position: "absolute", left: 0, width: 1080, top: y, textAlign: "center", color, fontFamily: "'Avenir Next', sans-serif",
      fontWeight: 800, fontSize: 88, lineHeight: 1, textShadow: "0 6px 26px rgba(20,10,80,0.9)", transform: `scale(${0.6 + 0.4 * k})`, opacity: Math.min(1, k * 1.6) }}>{children}</div>
  );
};

export const Tower = () => {
  const { width, height, fps } = useVideoConfig();
  const after = useCurrentFrame() >= Math.round(BEAT * 6 * fps);
  const [handle] = useState(() => delayRender("starting the physics"));
  const ready = useRef(false);
  const onReady = () => { if (!ready.current) { ready.current = true; continueRender(handle); } };
  return (
    <AbsoluteFill style={{ background: "#3b2a9c" }}>
      <ThreeCanvas width={width} height={height} shadows camera={{ fov: 42, position: [-2.4, 4.4, 15.5] }}>
        <color attach="background" args={["#3b2a9c"]} />
        <fog attach="fog" args={["#3b2a9c", 18, 42]} />
        <hemisphereLight args={["#ffffff", "#5a46d0", 1.5]} />
        <directionalLight position={[6, 14, 10]} intensity={2.6} castShadow shadow-mapSize={[2048, 2048]}
          shadow-camera-left={-14} shadow-camera-right={14} shadow-camera-top={14} shadow-camera-bottom={-14} />
        <Suspense fallback={null}>
          <Physics paused={false} updateLoop="independent" timeStep={1 / HZ} interpolate={false}>
            <World onReady={onReady} />
          </Physics>
        </Suspense>
      </ThreeCanvas>
      {after
        ? <><Line at={BEAT * 6} y={220} color="#ffd23f">All it took was</Line><Line at={BEAT * 6} y={324} color="#ffd23f">one bad skill.</Line></>
        : <><Line at={0} y={220} color="#ffffff">You gave it access</Line><Line at={BEAT} y={324} color="#ffffff">to everything.</Line></>}
    </AbsoluteFill>
  );
};
