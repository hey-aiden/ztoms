import { useEffect, useState } from "react";

export default function App() {
  const [message, setMessage] = useState("loading…");

  useEffect(() => {
    fetch("/ztoms/preview/api/hello")
      .then((r) => r.json())
      .then((d) => setMessage(d.message ?? "ok"))
      .catch(() => setMessage("backend unreachable"));
  }, []);

  return (
    <div>
      <h1>Generated Site</h1>
      <p>Backend says: {message}</p>
    </div>
  );
}
