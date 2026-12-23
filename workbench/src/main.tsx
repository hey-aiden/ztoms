import { createRoot } from "react-dom/client";
import App from "./App";
import "./styles.css";

// 注意：不包 StrictMode。StrictMode 在开发模式下会把组件挂载两次，
// 导致 useEffect 里的 listFiles/getSession 等请求被重复发送。
createRoot(document.getElementById("root")!).render(<App />);
