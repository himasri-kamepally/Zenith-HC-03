import React, { useEffect, useRef } from "react";
import * as THREE from "three";
import { prefersReducedMotion } from "./reactbits/MotionPrimitives";

/**
 * Lightweight low-poly 3D geometric core (wireframe icosahedron + inner core +
 * 2 thin orbital torus rings + 6 signal nodes) in the Botanical Light palette.
 * Pauses rendering whenever out of viewport and respects prefers-reduced-motion.
 */
const Scene3D: React.FC = () => {
  const mountRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (
      typeof window === "undefined" ||
      typeof window.matchMedia !== "function" ||
      prefersReducedMotion()
    ) {
      return;
    }
    const container = mountRef.current;
    if (!container) return;

    let renderer: THREE.WebGLRenderer | null = null;
    try {
      renderer = new THREE.WebGLRenderer({ alpha: true, antialias: true, powerPreference: "low-power" });
    } catch {
      return;
    }

    const dpr = Math.min(window.devicePixelRatio || 1, 1.5);
    renderer.setPixelRatio(dpr);
    renderer.setSize(container.clientWidth || 600, container.clientHeight || 600);
    container.appendChild(renderer.domElement);

    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(
      42,
      (container.clientWidth || 1) / (container.clientHeight || 1),
      0.1,
      100
    );
    camera.position.set(0, 0, 6.2);

    const group = new THREE.Group();
    scene.add(group);

    // 1. Low-poly wireframe icosahedron (Eucalyptus #98AA9D)
    const icoGeo = new THREE.IcosahedronGeometry(1.55, 0);
    const icoMat = new THREE.MeshBasicMaterial({
      color: 0x697c70,
      wireframe: true,
      transparent: true,
      opacity: 0.28,
    });
    const icoMesh = new THREE.Mesh(icoGeo, icoMat);
    group.add(icoMesh);

    // 2. Soft inner translucent core (Mist #B3C9D6)
    const coreGeo = new THREE.IcosahedronGeometry(0.92, 1);
    const coreMat = new THREE.MeshBasicMaterial({
      color: 0xb3c9d6,
      transparent: true,
      opacity: 0.22,
    });
    const coreMesh = new THREE.Mesh(coreGeo, coreMat);
    group.add(coreMesh);

    // 3. Two thin orbital torus rings
    const ring1Geo = new THREE.TorusGeometry(2.15, 0.015, 8, 48);
    const ring1Mat = new THREE.MeshBasicMaterial({
      color: 0x98aa9d,
      transparent: true,
      opacity: 0.45,
    });
    const ring1 = new THREE.Mesh(ring1Geo, ring1Mat);
    ring1.rotation.set(Math.PI / 3.2, Math.PI / 6, 0);
    group.add(ring1);

    const ring2Geo = new THREE.TorusGeometry(2.5, 0.012, 8, 48);
    const ring2Mat = new THREE.MeshBasicMaterial({
      color: 0x697c70,
      transparent: true,
      opacity: 0.28,
    });
    const ring2 = new THREE.Mesh(ring2Geo, ring2Mat);
    ring2.rotation.set(-Math.PI / 3.5, -Math.PI / 5, 0);
    group.add(ring2);

    // 4. Six orbital signal nodes
    const nodeGeo = new THREE.SphereGeometry(0.055, 12, 12);
    const nodeMat = new THREE.MeshBasicMaterial({
      color: 0x2d3536,
      transparent: true,
      opacity: 0.42,
    });
    const nodes: THREE.Mesh[] = [];
    for (let i = 0; i < 6; i++) {
      const angle = (i / 6) * Math.PI * 2;
      const node = new THREE.Mesh(nodeGeo, nodeMat);
      node.position.set(Math.cos(angle) * 2.15, Math.sin(angle) * 0.9, Math.sin(angle) * 1.4);
      group.add(node);
      nodes.push(node);
    }

    let inView = true;
    let raf = 0;

    const animate = () => {
      if (!inView || !renderer) return;
      group.rotation.y += 0.0028;
      group.rotation.x = Math.sin(Date.now() * 0.0004) * 0.12;
      ring1.rotation.z += 0.0018;
      ring2.rotation.z -= 0.0014;
      renderer.render(scene, camera);
      raf = requestAnimationFrame(animate);
    };

    const onResize = () => {
      if (!container || !renderer) return;
      const w = Math.max(1, container.clientWidth);
      const h = Math.max(1, container.clientHeight);
      camera.aspect = w / h;
      camera.updateProjectionMatrix();
      renderer.setSize(w, h);
    };

    const obs =
      typeof IntersectionObserver !== "undefined"
        ? new IntersectionObserver((entries) => {
            inView = entries.some((e) => e.isIntersecting);
            if (inView && !raf) {
              raf = requestAnimationFrame(animate);
            } else if (!inView && raf) {
              cancelAnimationFrame(raf);
              raf = 0;
            }
          })
        : null;
    obs?.observe(container);
    window.addEventListener("resize", onResize);
    raf = requestAnimationFrame(animate);

    return () => {
      cancelAnimationFrame(raf);
      obs?.disconnect();
      window.removeEventListener("resize", onResize);
      icoGeo.dispose();
      icoMat.dispose();
      coreGeo.dispose();
      coreMat.dispose();
      ring1Geo.dispose();
      ring1Mat.dispose();
      ring2Geo.dispose();
      ring2Mat.dispose();
      nodeGeo.dispose();
      nodeMat.dispose();
      renderer?.dispose();
      if (renderer?.domElement && renderer.domElement.parentNode === container) {
        container.removeChild(renderer.domElement);
      }
    };
  }, []);

  return (
    <div
      ref={mountRef}
      aria-hidden="true"
      style={{
        position: "absolute",
        inset: 0,
        pointerEvents: "none",
        zIndex: 1,
        opacity: 0.78,
      }}
    />
  );
};

export default Scene3D;
