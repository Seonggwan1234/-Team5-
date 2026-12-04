import { useState } from "react";
import { Navigate, NavLink, Route, Routes, useMatch } from "react-router-dom";
import { useApp } from "./AppContext.jsx";
import FamilyMark from "./FamilyMark.jsx";
import {
  DEMO_MEMBERS,
  loadDemoDisconnections,
  saveDemoDisconnections,
} from "./guardianFamily.js";
import AlertsScreen from "./screens/AlertsScreen.jsx";
import AnalyzingScreen from "./screens/AnalyzingScreen.jsx";
import HistoryScreen from "./screens/HistoryScreen.jsx";
import HomeScreen from "./screens/HomeScreen.jsx";
import ParentInfoScreen from "./screens/ParentInfoScreen.jsx";
import ResultScreen from "./screens/ResultScreen.jsx";
import SettingsScreen from "./screens/SettingsScreen.jsx";

const PARENT_TABS = [
  ["/", "🏠", "확인"],
  ["/history", "🕘", "기록"],
  ["/settings", "⚙️", "설정"],
];
const CHILD_TABS = [
  ["/", "🔔", "알림"],
  ["/parent", "👵", "부모님"],
  ["/settings", "⚙️", "설정"],
];

export default function AppRoutes() {
  const { role, settings } = useApp();
  const [disconnectedMembers, setDisconnectedMembers] = useState(
    loadDemoDisconnections,
  );
  const homeRoute = useMatch("/");
  const isParent = role === "parent";
  const tabs = isParent ? PARENT_TABS : CHILD_TABS;
  const familyMembers = DEMO_MEMBERS.filter(
    (member) => !disconnectedMembers.includes(member.id),
  );

  function disconnectMember(id) {
    const next = [...disconnectedMembers, id];
    saveDemoDisconnections(next);
    setDisconnectedMembers(next);
  }

  return (
    <>
      <div className="bar">
        {!isParent || homeRoute ? (
          <span className="bar-brand">
            <FamilyMark compact />
            SAFE FAMILY
          </span>
        ) : (
          <span>🛡️ SAFE FAMILY</span>
        )}
        <small>{isParent ? `${settings.parentName}님` : "보호자 모드"}</small>
      </div>
      <Routes>
        <Route
          path="/"
          element={
            isParent ? <HomeScreen /> : <AlertsScreen members={familyMembers} />
          }
        />
        <Route
          path="/analyzing"
          element={isParent ? <AnalyzingScreen /> : <Navigate to="/" />}
        />
        <Route
          path="/result"
          element={isParent ? <ResultScreen /> : <Navigate to="/" />}
        />
        <Route
          path="/history"
          element={isParent ? <HistoryScreen /> : <Navigate to="/" replace />}
        />
        <Route
          path="/parent"
          element={
            isParent ? (
              <Navigate to="/" replace />
            ) : (
              <ParentInfoScreen
                members={familyMembers}
                onDisconnect={disconnectMember}
              />
            )
          }
        />
        <Route path="/settings" element={<SettingsScreen />} />
        <Route path="*" element={<Navigate to="/" />} />
      </Routes>
      <nav className="tabs">
        {tabs.map(([to, icon, label]) => (
          <NavLink key={to} to={to} end>
            <b>{icon}</b>
            {label}
          </NavLink>
        ))}
      </nav>
    </>
  );
}
