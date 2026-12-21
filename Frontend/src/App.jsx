import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import DesignPage from "./pages/DesignPage.jsx";
import ForgotPage from "./pages/ForgotPage.jsx";
import HomePage from "./pages/HomePage.jsx";
import LoginPage from "./pages/LoginPage.jsx";
import MagicPage from "./pages/MagicPage.jsx";
import ResetPage from "./pages/ResetPage.jsx";
import SignupPage from "./pages/SignupPage.jsx";
import VerifyPage from "./pages/VerifyPage.jsx";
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
        <Route path="/home" element={<HomePage />} />
        <Route path="/design" element={<DesignPage />} />
        <Route path="*" element={<Navigate to="/login" replace />} />
      </Routes>
    </BrowserRouter>
  );
}

export default App;
