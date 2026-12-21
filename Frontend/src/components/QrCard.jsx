import { useRef, useState } from "react";
import { Download, QrCode } from "lucide-react";

/**
 * Physical-looking QR code card with quiet-zone margin, layered shadow,
 * subtle cursor-following 3D tilt, and light sheen sweep.
 */
function QrCard({
  src,
  code,
  size = 168,
  onDownloadPng,
  onDownloadSvg,
  busyFormat = null,
}) {
  const cardRef = useRef(null);
  const [transform, setTransform] = useState("rotateX(0deg) rotateY(0deg)");

  function handleMouseMove(event) {
    const el = cardRef.current;
    if (!el) return;
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;

    const rect = el.getBoundingClientRect();
    const x = event.clientX - rect.left;
    const y = event.clientY - rect.top;
    const px = x / rect.width;
    const py = y / rect.height;
    const rotY = (px - 0.5) * 14;
    const rotX = (0.5 - py) * 14;

    setTransform(`rotateX(${rotX.toFixed(2)}deg) rotateY(${rotY.toFixed(2)}deg)`);
    el.style.setProperty("--sheen-x", `${(px * 100).toFixed(1)}%`);
    el.style.setProperty("--sheen-y", `${(py * 100).toFixed(1)}%`);
  }

  function handleMouseLeave() {
    setTransform("rotateX(0deg) rotateY(0deg)");
  }

  return (
    <div className="inline-flex flex-col items-center gap-3">
      <div className="snip-qr-stage">
        <div
          ref={cardRef}
          onMouseMove={handleMouseMove}
          onMouseLeave={handleMouseLeave}
          style={{ transform }}
          className="snip-qr-card"
        >
          <div className="snip-qr-sheen" aria-hidden="true" />
          <div className="snip-qr-inner">
            {src ? (
              <img
                src={src}
                alt={`QR code for ${code}`}
                width={size}
                height={size}
                className="block rounded-[4px]"
                style={{ imageRendering: "pixelated" }}
              />
            ) : (
              <div
                style={{ width: size, height: size }}
                className="flex flex-col items-center justify-center gap-2 text-[var(--blue-slate)]"
              >
                <QrCode size={42} strokeWidth={1.5} aria-hidden="true" />
                <span className="font-mono-code text-xs">snip.to/{code}</span>
              </div>
            )}
          </div>
          {code && (
            <p className="mt-2.5 font-mono-code text-xs font-medium text-[var(--jet-black)]">
              snip.to/{code}
            </p>
          )}
        </div>
      </div>

      {(onDownloadPng || onDownloadSvg) && (
        <div className="flex items-center gap-2">
          {onDownloadPng && (
            <button
              type="button"
              onClick={onDownloadPng}
              disabled={busyFormat === "png"}
              className="snip-btn snip-btn-secondary snip-btn-sm"
            >
              <Download size={13} strokeWidth={1.75} aria-hidden="true" />
              <span>{busyFormat === "png" ? "Saving..." : "PNG"}</span>
            </button>
          )}
          {onDownloadSvg && (
            <button
              type="button"
              onClick={onDownloadSvg}
              disabled={busyFormat === "svg"}
              className="snip-btn snip-btn-secondary snip-btn-sm"
            >
              <Download size={13} strokeWidth={1.75} aria-hidden="true" />
              <span>{busyFormat === "svg" ? "Saving..." : "SVG"}</span>
            </button>
          )}
        </div>
      )}
    </div>
  );
}

export default QrCard;
