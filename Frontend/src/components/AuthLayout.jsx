import { Link } from "react-router-dom";
import Logo from "./Logo.jsx";

function AuthLayout({ title, subtitle, footer, children }) {
  return (
    <div className="min-h-screen bg-[var(--light-cyan)] px-4 py-8 flex flex-col justify-center">
      <div className="mx-auto w-full max-w-[440px] animate-fade-up">
        <div className="mb-6 flex items-center justify-between">
          <Link to="/login" className="inline-flex items-center">
            <Logo />
          </Link>
          <Link
            to="/design"
            className="text-xs font-medium text-[var(--blue-slate)] hover:text-[var(--jet-black)] transition-colors"
          >
            Design system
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
  );
}

export default AuthLayout;
