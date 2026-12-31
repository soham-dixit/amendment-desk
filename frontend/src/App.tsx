import { useEffect, useState } from "react";
import { BordereauView } from "./Bordereau";
import { CaseView } from "./CaseView";
import { Inbox } from "./Inbox";

const contactEmail: string | undefined = import.meta.env.VITE_CONTACT_EMAIL;

/** Hash routing keeps the app a plain static site with no server rewrites. */
function useRoute() {
  const [hash, setHash] = useState(window.location.hash);
  useEffect(() => {
    const onChange = () => {
      setHash(window.location.hash);
      window.scrollTo(0, 0);
    };
    window.addEventListener("hashchange", onChange);
    return () => window.removeEventListener("hashchange", onChange);
  }, []);
  return hash.replace(/^#\/?/, "").split("/");
}

export function App() {
  const [page, id] = useRoute();
  return (
    <>
      <header className="top">
        <div className="wrap">
          <a className="wordmark" href="#/">
            Amendment Desk
          </a>
          <nav>
            <a href="#/" aria-current={page === "" ? "page" : undefined}>
              Inbox
            </a>
            <a href="#/bordereau" aria-current={page === "bordereau" ? "page" : undefined}>
              Bordereau
            </a>
          </nav>
        </div>
      </header>

      <main className="wrap">
        {page === "cases" && id ? <CaseView key={id} id={id} /> : page === "bordereau" ? <BordereauView /> : <Inbox />}
      </main>

      <footer>
        <div className="wrap">
          <p>
            <strong>Built by Soham Dixit</strong>
          </p>
          <p className="links">
            <a href="https://www.linkedin.com/in/soham-dixit/" target="_blank" rel="noreferrer">
              LinkedIn
            </a>
            <a href="https://github.com/soham-dixit/amendment-desk" target="_blank" rel="noreferrer">
              GitHub
            </a>
            {contactEmail && <a href={`mailto:${contactEmail}`}>{contactEmail}</a>}
          </p>
          <p className="fine">
            Brokers, people and policies are fictional. Vehicle data is
            RDW open data. Don't paste real personal information.
          </p>
        </div>
      </footer>
    </>
  );
}
