import { useEffect, useRef, useState } from "react";
import type { AnatomyRegionId } from "./AnatomyFocusViewer";

const atlasParts: Record<AnatomyRegionId, string[]> = {
  neuro: ["brain"],
  cardiac: ["heart"],
  pulmonary: ["lung_left", "lung_right"],
  abdomen_surgical: ["liver", "stomach", "small_intestine"],
  renal: ["kidney_left", "kidney_right"],
  pelvic: ["pelvis"],
  ortho_hip: ["femur_left", "femur_right"],
  systemic: [],
};

const additionalParts: Record<string, AnatomyRegionId> = {
  skull: "neuro", nerves: "neuro", trachea: "pulmonary", diaphragm: "pulmonary",
  coronary_arteries: "cardiac", coronary_veins: "cardiac",
  large_intestine: "abdomen_surgical", pancreas: "abdomen_surgical", gallbladder: "abdomen_surgical",
  spleen: "abdomen_surgical", ureter_left: "renal", ureter_right: "renal", bladder: "pelvic",
  patella_left: "ortho_hip", patella_right: "ortho_hip", tibia_left: "ortho_hip", tibia_right: "ortho_hip",
  arteries: "systemic", veins: "systemic", aorta: "systemic", skin: "systemic",
};

let atlasDocument: Promise<string> | undefined;
function loadAtlas() {
  atlasDocument ??= fetch("/assets/anatomy-atlas.html").then((response) => {
    if (!response.ok) throw new Error("Atlas could not be loaded");
    return response.text();
  }).catch((error) => {
    atlasDocument = undefined;
    throw error;
  });
  return atlasDocument;
}

export function AnatomyAtlasFrame({ primary, onSelect, onFallback }: {
  primary: AnatomyRegionId;
  onSelect: (region: AnatomyRegionId) => void;
  onFallback: () => void;
}) {
  const frame = useRef<HTMLIFrameElement>(null);
  const [document, setDocument] = useState<string>();
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    let cancelled = false;
    loadAtlas().then((html) => { if (!cancelled) setDocument(html); })
      .catch(() => { if (!cancelled) setFailed(true); });
    return () => { cancelled = true; };
  }, []);

  function sendFocus() {
    const parts = atlasParts[primary];
    frame.current?.contentWindow?.postMessage({ type: "lumera-atlas-focus", parts, focus: parts[0] }, "*");
  }

  useEffect(() => {
    const receive = (event: MessageEvent) => {
      if (event.source !== frame.current?.contentWindow || event.origin !== "null") return;
      if (event.data?.type === "lumera-atlas-ready") sendFocus();
      if (event.data?.type !== "lumera-atlas-part" || typeof event.data.partId !== "string") return;
      const part = event.data.partId;
      const region = (Object.keys(atlasParts) as AnatomyRegionId[]).find((id) => atlasParts[id].includes(part));
      const selection = region ?? (Object.hasOwn(additionalParts, part) ? additionalParts[part] : undefined);
      if (selection) onSelect(selection);
    };
    window.addEventListener("message", receive);
    sendFocus();
    return () => window.removeEventListener("message", receive);
  }, [primary, onSelect]);

  return (
    <div className="anatomy-atlas">
      {failed ? <div className="anatomy-atlas__status">3D atlas unavailable. <button type="button" onClick={onFallback}>Use body map</button></div>
        : !document ? <div className="anatomy-atlas__status">Loading the interactive 3D atlas…</div>
          : <iframe ref={frame} title="Interactive 3D anatomy atlas" srcDoc={document} sandbox="allow-scripts" referrerPolicy="no-referrer" onLoad={sendFocus} />}
      <div className="anatomy-atlas__caption"><span>Drag to rotate · Scroll to zoom · Select an organ</span><a href="https://dbarchive.biosciencedbc.jp/en/bodyparts3d/lic.html" target="_blank" rel="noreferrer">BodyParts3D · CC BY 4.0</a></div>
    </div>
  );
}
