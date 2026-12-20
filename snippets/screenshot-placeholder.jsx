export const ScreenshotPlaceholder = ({ image, src, title, caption, description, lang = "zh", demo, aspectRatio }) => {
  const source = image || src;
  const label = title || caption || (lang === "en" ? "Gameplay screenshot" : "游戏截图");
  const [ready, setReady] = useState(false);
  const [showDemo, setShowDemo] = useState(false);
  const [demoStatus, setDemoStatus] = useState("idle");
  const [demoHtml, setDemoHtml] = useState("");
  const [demoRetry, setDemoRetry] = useState(0);
  const imageRef = useRef(null);

  useEffect(() => {
    if (!showDemo || !demo) return;
    let active = true;
    setDemoStatus("loading");
    // Update this filename whenever tools/build-kite-demo.py produces a new payload.
    fetch("/demos/kite-mc/payload-0c7d0901.json")
      .then((response) => {
        if (!response.ok) throw new Error("Demo payload unavailable");
        return response.json();
      })
      .then(({ d: encoded }) => {
        const html = new TextDecoder().decode(Uint8Array.from(atob(encoded.trim()), (char) => char.charCodeAt(0)));
        const config = JSON.stringify({ scene: demo, lang: lang === "en" ? "en" : "zh" }).replace(/</g, "\\u003c");
        const injected = html.replace("<head>", `<head><script>window.__KITE_DEMO__=${config}</script>`);
        if (!injected.includes("window.__KITE_DEMO__")) throw new Error("Demo configuration injection failed");
        if (active) {
          setDemoHtml(injected);
          setDemoStatus("ready");
        }
      })
      .catch(() => {
        if (active) setDemoStatus("error");
      });
    return () => { active = false; };
  }, [demo, demoRetry, lang, showDemo]);

  useEffect(() => {
    const current = imageRef.current;
    setReady(Boolean(current && current.complete && current.naturalWidth > 0));
  }, [source]);

  return (
    <figure className={`km-screenshot${demo ? " km-screenshot-interactive" : ""}`}>
      {demo ? (
        <div className="km-screenshot-toggle" role="group" aria-label={lang === "en" ? "Screenshot or interactive demo" : "截图或互动演示"}>
          <button type="button" aria-pressed={!showDemo} onClick={() => setShowDemo(false)}>
            {lang === "en" ? "Image" : "图片"}
          </button>
          <button type="button" aria-pressed={showDemo} onClick={() => { setDemoStatus("idle"); setDemoHtml(""); setDemoRetry((retry) => retry + 1); setShowDemo(true); }}>
            {lang === "en" ? "Interactive demo" : "互动演示"}
          </button>
        </div>
      ) : null}
      <div className="km-screenshot-frame" style={demo && aspectRatio ? { aspectRatio } : undefined}>
        {showDemo && demo && demoStatus === "ready" ? (
          <iframe
            srcDoc={demoHtml}
            title={label}
            loading="lazy"
            className="km-screenshot-demo"
          />
        ) : (!showDemo || demoStatus === "error") && source ? (
          <img
            ref={imageRef}
            src={source}
            alt={label}
            className={ready ? "km-screenshot-image" : "km-screenshot-image km-screenshot-pending"}
            onLoad={() => setReady(true)}
            onError={() => setReady(false)}
          />
        ) : null}
        {showDemo && demoStatus !== "ready" && demoStatus !== "error" ? (
          <div className="km-screenshot-placeholder" role="status" aria-live="polite"><strong>{lang === "en" ? "Loading interactive demo…" : "正在加载互动演示…"}</strong></div>
        ) : null}
        {showDemo && demoStatus === "error" ? (
          <div>
            <p role="status">{lang === "en" ? "The interactive demo could not load. Showing the screenshot instead." : "互动演示加载失败，已回退显示截图。"}</p>
          </div>
        ) : null}
        {!showDemo && !ready ? (
          <div className="km-screenshot-placeholder">
            <svg width="36" height="36" viewBox="0 0 36 36" fill="none" aria-hidden="true">
              <rect x="5" y="6" width="26" height="24" rx="4" stroke="currentColor" strokeWidth="1.5" />
              <circle cx="13" cy="13" r="2.5" stroke="currentColor" strokeWidth="1.5" />
              <path d="M6 26L14 19L19 23L24 16L31 24" stroke="currentColor" strokeWidth="1.5" strokeLinejoin="round" />
            </svg>
            <strong>{label}</strong>
            <p>{description || (lang === "en" ? "A real gameplay screenshot will be added here." : "此处预留真实游戏截图。")}</p>
          </div>
        ) : null}
      </div>
      <figcaption>{label}</figcaption>
    </figure>
  );
};
