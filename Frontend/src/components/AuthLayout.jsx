import { Link } from "react-router-dom";
import Logo from "./Logo.jsx";

function AuthLayout({ title, subtitle, footer, children }) {
  return (
    <div className="flex min-h-screen bg-[#f7f9fc]">
      <aside className="hidden w-[380px] shrink-0 flex-col justify-center gap-4 bg-[#0f1429] p-10 lg:flex">
        <span className="w-fit rounded-lg bg-indigo-600 px-3 py-1.5 font-bold text-white">s/ snip</span>
        <h2 className="text-3xl font-semibold !text-white">Short links your whole team can trust</h2>
        <p className="text-sm leading-6 text-slate-300">One company per email domain. Workspaces for every campaign, QR codes for posters, and click reports.</p>
      </aside>
      <div className="flex flex-1 flex-col justify-center px-4 py-8">
      <div className="mx-auto w-full max-w-[440px] animate-fade-up">
        <div className="mb-6 flex items-center justify-between">
          <Link to="/login" className="inline-flex items-center">
            <Logo />
          </Link>
        </div>

        <div className="snip-card">
          <div className="mb-6">
            <h1 className="text-2xl font-semibold text-[var(--jet-black)]">
              {title}
            </h1>
            {subtitle && (
              <p className="mt-1.5 text-sm leading-5 text-[var(--blue-slate)]">
                {subtitle}
              </p>
            )}
          </div>
          {children}
        </div>

        {footer && (
          <div className="mt-5 text-center text-sm text-[var(--blue-slate)]">
            {footer}
          </div>
        )}
      </div>
      </div>
    </div>
  );
}

export default AuthLayout;
