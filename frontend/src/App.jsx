import { AppProvider, useApp } from "./AppContext.jsx";
import AppRoutes from "./AppRoutes.jsx";
import RoleSelectScreen from "./screens/RoleSelectScreen.jsx";
import SetupScreen from "./screens/SetupScreen.jsx";

function AppContent() {
  const { role, linked, settings, toast, dismissToast } = useApp();
  const ready =
    role === "parent" ? Boolean(settings.parentName && settings.code) : linked;

  return (
    <div className="app">
      {toast && (
        <div className="toast" onClick={dismissToast}>
          <b>{toast.title}</b>
          <span>{toast.body}</span>
        </div>
      )}
      {!role ? <RoleSelectScreen /> : !ready ? <SetupScreen /> : <AppRoutes />}
    </div>
  );
}

export default function App() {
  return (
    <AppProvider>
      <AppContent />
    </AppProvider>
  );
}
