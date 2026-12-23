import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import AppShell from "./app/AppShell.jsx";
import ConsoleShell, { Audit, Company, EmailLog, Health, Users } from "./app/Console.jsx";
import { LinkDetail, Links } from "./app/Links.jsx";
import { Notifications, Reports } from "./app/Reports.jsx";
import { NewWorkspace, People, SharedWithMe, Trash, Workspaces } from "./app/Workspace.jsx";
import DesignPage from "./pages/DesignPage.jsx";
import ForgotPage from "./pages/ForgotPage.jsx";
import LoginPage from "./pages/LoginPage.jsx";
import MagicPage from "./pages/MagicPage.jsx";
import ResetPage from "./pages/ResetPage.jsx";
import SignupPage from "./pages/SignupPage.jsx";
import VerifyPage from "./pages/VerifyPage.jsx";
import HomeRedirect from "./app/HomeRedirect.jsx";
import { InviteAcceptPage, PublicErrorPage, PublicPreviewPage } from "./pages/PublicPages.jsx";

function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<Navigate to="/login" replace />} />
        <Route path="/signup" element={<SignupPage />} />
        <Route path="/verify" element={<VerifyPage />} />
        <Route path="/login" element={<LoginPage />} />
        <Route path="/forgot" element={<ForgotPage />} />
        <Route path="/reset" element={<ResetPage />} />
        <Route path="/magic" element={<MagicPage />} />
        <Route path="/invite/accept" element={<InviteAcceptPage />} />
        <Route path="/preview/:code" element={<PublicPreviewPage />} />
        <Route path="/link-not-found" element={<PublicErrorPage />} />
        <Route path="/link-gone" element={<PublicErrorPage expired />} />
        <Route path="/home" element={<HomeRedirect />} />
        <Route path="/app" element={<AppShell />}>
          <Route path="workspaces" element={<Workspaces />} />
          <Route path="workspaces/new" element={<NewWorkspace />} />
          <Route path="links" element={<Links />} />
          <Route path="links/:id" element={<LinkDetail />} />
          <Route path="trash" element={<Trash />} />
          <Route path="people" element={<People />} />
          <Route path="shared" element={<SharedWithMe />} />
          <Route path="reports" element={<Reports />} />
          <Route path="notifications" element={<Notifications />} />
        </Route>
        <Route path="/console" element={<ConsoleShell />}>
          <Route path="users" element={<Users />} />
          <Route path="workspace" element={<Company />} />
          <Route path="audit" element={<Audit />} />
          <Route path="email" element={<EmailLog />} />
          <Route path="health" element={<Health />} />
        </Route>
        <Route path="/design" element={<DesignPage />} />
        <Route path="*" element={<Navigate to="/login" replace />} />
      </Routes>
    </BrowserRouter>
  );
}

export default App;
