import { useEffect, useState } from "react";

type ApiHealth = "loading" | "ok" | "error";

export default function App() {
  const [api, setApi] = useState<ApiHealth>("loading");

  useEffect(() => {
    const controller = new AbortController();

    fetch("/api/v1/health", { signal: controller.signal })
      .then((response) => {
        if (!response.ok) throw new Error("API unavailable");
        return response.json();
      })
      .then(() => setApi("ok"))
      .catch((error: unknown) => {
        if (error instanceof Error && error.name !== "AbortError") {
          setApi("error");
        }
      });

    return () => controller.abort();
  }, []);

  return (
    <main className="page-shell">
      <section className="welcome-card">
        <div className="eyebrow">PROJECT SCAFFOLD · 0.1.0</div>
        <div className="brand-mark" aria-hidden="true">
          {"{ }"}
        </div>
        <h1>Learning Tutor est initialisé.</h1>
        <p className="intro">
          React est servi par FastAPI. Le frontend sera compilé dans les fichiers
          statiques du backend pour être déployé sur une seule URL Render.
        </p>
        <div className="status-row">
          <span className={`status-dot status-${api}`} />
          <span>API FastAPI</span>
          <strong>
            {api === "loading"
              ? "Vérification…"
              : api === "ok"
                ? "Connectée"
                : "Indisponible"}
          </strong>
        </div>
        <div className="stack">
          <span>React</span>
          <span>TypeScript</span>
          <span>FastAPI</span>
          <span>MongoDB</span>
          <span>Render</span>
        </div>
        <a href="/docs" className="api-link">
          Explorer la documentation API <span aria-hidden="true">↗</span>
        </a>
      </section>
      <footer>Base de travail · À construire selon les besoins du produit</footer>
    </main>
  );
}
