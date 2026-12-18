import React, { Component, useRef } from "react";
import { Canvas, useFrame } from "@react-three/fiber";
import type * as THREE from "three";

interface SceneProps {
  inView: boolean;
  reducedMotion: boolean;
}

const GeometricCore: React.FC<{ reducedMotion: boolean }> = ({ reducedMotion }) => {
  const outerRef = useRef<THREE.Mesh>(null);
  const ring1Ref = useRef<THREE.Mesh>(null);
  const ring2Ref = useRef<THREE.Mesh>(null);
  const nodesRef = useRef<THREE.Group>(null);

  useFrame((_, delta) => {
    if (reducedMotion) return;
    const step = Math.min(delta, 0.05);
    if (outerRef.current) {
      outerRef.current.rotation.y += step * 0.18;
      outerRef.current.rotation.x += step * 0.08;
    }
    if (ring1Ref.current) ring1Ref.current.rotation.z += step * 0.14;
    if (ring2Ref.current) ring2Ref.current.rotation.x -= step * 0.12;
    if (nodesRef.current) nodesRef.current.rotation.y += step * 0.15;
  });

  const nodePositions: [number, number, number][] = [
    [2.3, 0.6, 0.2],
    [-2.2, -0.5, 0.4],
    [0.5, 2.25, -0.3],
    [-0.7, -2.2, 0.5],
    [1.6, -1.5, -0.8],
    [-1.6, 1.5, 0.7],
  ];

  return (
    <group position={[0.4, 0, 0]}>
      {/* Low-poly translucent wireframe icosahedron */}
      <mesh ref={outerRef}>
        <icosahedronGeometry args={[1.55, 1]} />
        <meshStandardMaterial color="#287C78" wireframe transparent opacity={0.28} />
      </mesh>

      {/* Inner soft sky core */}
      <mesh>
        <icosahedronGeometry args={[0.92, 1]} />
        <meshStandardMaterial color="#B9D7E8" transparent opacity={0.34} roughness={0.4} metalness={0.05} />
      </mesh>

      {/* Two thin orbital torus rings */}
      <mesh ref={ring1Ref} rotation={[1.15, 0.3, 0]}>
        <torusGeometry args={[2.15, 0.016, 12, 32]} />
        <meshBasicMaterial color="#18324A" transparent opacity={0.18} />
      </mesh>
      <mesh ref={ring2Ref} rotation={[-0.65, 0.9, 0.4]}>
        <torusGeometry args={[2.45, 0.014, 12, 32]} />
        <meshBasicMaterial color="#C96A52" transparent opacity={0.22} />
      </mesh>

      {/* Six low-poly orbital signal nodes */}
      <group ref={nodesRef}>
        {nodePositions.map((pos, idx) => (
          <mesh key={idx} position={pos}>
            <sphereGeometry args={[0.075, 16, 16]} />
            <meshBasicMaterial color={idx % 3 === 0 ? "#C96A52" : "#287C78"} transparent opacity={0.78} />
          </mesh>
        ))}
      </group>
    </group>
  );
};

class CanvasErrorBoundary extends Component<{ children: React.ReactNode }, { failed: boolean }> {
  state = { failed: false };
  static getDerivedStateFromError() {
    return { failed: true };
  }
  render() {
    return this.state.failed ? null : this.props.children;
  }
}

export const Scene3D: React.FC<SceneProps> = ({ inView, reducedMotion }) => {
  return (
    <CanvasErrorBoundary>
      <div
        aria-hidden="true"
        style={{
          position: "absolute",
          inset: 0,
          pointerEvents: "none",
          opacity: 0.72,
        }}
      >
        <Canvas
          dpr={[1, 1.5]}
          frameloop={inView && !reducedMotion ? "always" : "demand"}
          camera={{ position: [0, 0, 6.2], fov: 42 }}
          gl={{ alpha: true, antialias: true, powerPreference: "low-power" }}
        >
          <ambientLight intensity={1.1} />
          <directionalLight position={[4, 6, 5]} intensity={1.1} color="#ffffff" />
          <GeometricCore reducedMotion={reducedMotion} />
        </Canvas>
      </div>
    </CanvasErrorBoundary>
  );
};

export default Scene3D;
