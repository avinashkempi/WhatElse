import { useEffect, useState } from "react";
import { Review } from "./pages/Review";
import { Workspace } from "./pages/Workspace";

export function App() {
  const [hash, setHash] = useState(location.hash);
  useEffect(() => {
    const update = () => setHash(location.hash);
    window.addEventListener("hashchange", update);
    return () => window.removeEventListener("hashchange", update);
  }, []);
  return hash.startsWith("#review/") ? <Review key={hash} token={hash.slice(8)} /> : <Workspace />;
}

export default App;
