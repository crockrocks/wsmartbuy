import { Link, NavLink, useNavigate } from 'react-router-dom';
import { signOut, useSession } from '../lib/session';

const navClass = ({ isActive }: { isActive: boolean }) =>
  `whitespace-nowrap text-sm transition-colors ${isActive ? 'text-ink underline underline-offset-[6px]' : 'text-muted hover:text-ink'}`;

export default function Header() {
  const { userId, email, profileComplete } = useSession();
  const navigate = useNavigate();

  return (
    <header className="sticky top-0 z-40 border-b border-line bg-paper/90 backdrop-blur">
      <div className="wrap flex h-16 items-center gap-4 sm:gap-6">
        <Link to="/" className="font-serif text-xl italic tracking-tight sm:text-2xl">
          wsmartbuy
        </Link>
        <nav className="flex items-center gap-4 sm:gap-5">
          <NavLink to="/shop" className={navClass}>
            Shop
          </NavLink>
          <NavLink to="/try-on" className={navClass}>
            Try on
          </NavLink>
        </nav>
        <div className="ml-auto flex items-center gap-2">
          {userId ? (
            <>
              {!profileComplete && (
                <Link to="/profile-setup" className="btn-quiet hidden sm:inline-flex">
                  Finish profile
                </Link>
              )}
              <span className="hidden max-w-[14rem] truncate text-sm text-muted md:inline" title={email ?? ''}>
                {email}
              </span>
              <button
                className="btn-line px-3.5 py-1.5"
                onClick={() => {
                  signOut();
                  navigate('/');
                }}
              >
                Sign out
              </button>
            </>
          ) : (
            <Link to="/login" className="btn-line px-3.5 py-1.5">
              Sign in
            </Link>
          )}
        </div>
      </div>
    </header>
  );
}
