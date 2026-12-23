import { lazy, Suspense } from 'react';
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import Header from './components/Header';
import Footer from './components/Footer';
import LandingPage from './pages/LandingPage';
import { useSession } from './lib/session';

const ShopPage = lazy(() => import('./pages/ShopPage'));
const TryOnPage = lazy(() => import('./pages/TryOnPage'));
const AuthPage = lazy(() => import('./pages/AuthPage'));
const ProfileSetupPage = lazy(() => import('./pages/ProfileSetupPage'));

const basename = import.meta.env.BASE_URL.replace(/\/$/, '') || undefined;

export default function App() {
  const { userId, profileComplete } = useSession();
  const home = userId && !profileComplete ? '/profile-setup' : '/shop';

  return (
    <BrowserRouter basename={basename}>
      <div className="flex min-h-screen flex-col">
        <Header />
        <main className="flex-1">
          <Suspense fallback={<div className="wrap py-24 label">Loading…</div>}>
            <Routes>
              <Route path="/" element={<LandingPage />} />
              <Route path="/shop" element={<ShopPage />} />
              <Route path="/try-on" element={<TryOnPage />} />
              <Route path="/virtual-tryon" element={<Navigate to="/try-on" replace />} />
              <Route path="/login" element={userId ? <Navigate to={home} replace /> : <AuthPage mode="login" />} />
              <Route path="/register" element={userId ? <Navigate to={home} replace /> : <AuthPage mode="register" />} />
              <Route
                path="/profile-setup"
                element={userId ? <ProfileSetupPage /> : <Navigate to="/login" replace />}
              />
              <Route path="*" element={<Navigate to="/" replace />} />
            </Routes>
          </Suspense>
        </main>
        <Footer />
      </div>
    </BrowserRouter>
  );
}
