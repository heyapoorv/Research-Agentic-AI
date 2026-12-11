import { BrowserRouter, Routes, Route, Outlet, Link, Navigate, useLocation } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { Beaker, BookOpen, Settings as SettingsIcon, LogOut } from 'lucide-react';
import { useAuth } from './hooks/useAuth';
// Create a client
const queryClient = new QueryClient();

function NavLink({ to, icon: Icon, label }: { to: string, icon: any, label: string }) {
  const location = useLocation();
  const isActive = location.pathname === to || (to === '/research' && location.pathname === '/');
  
  return (
    <Link 
      to={to} 
      className={`flex items-center px-3 py-2.5 text-sm font-medium rounded-lg transition-all duration-200 ${isActive ? 'bg-indigo-500/10 text-indigo-400' : 'text-neutral-400 hover:bg-neutral-800 hover:text-neutral-200'}`}
    >
      <Icon className={`w-4 h-4 mr-3 ${isActive ? 'text-indigo-400' : 'text-neutral-500'}`} />
      {label}
    </Link>
  );
}

function Layout() {
  const { logout } = useAuth();
  
  return (
    <div className="flex h-screen bg-neutral-50 text-neutral-900 font-sans">
      {/* Sidebar */}
      <aside className="w-64 bg-neutral-900 text-white flex flex-col">
        <div className="h-16 flex items-center px-6 border-b border-neutral-800">
          <Beaker className="w-5 h-5 text-indigo-400 mr-3" />
          <span className="font-semibold tracking-wide text-sm uppercase">Agentic Research</span>
        </div>
        <nav className="flex-1 p-4 space-y-2 overflow-y-auto">
          <NavLink to="/research" icon={BookOpen} label="Projects" />
          <NavLink to="/settings" icon={SettingsIcon} label="Settings" />
        </nav>
        <div className="p-4 border-t border-neutral-800">
          <button onClick={logout} className="flex items-center w-full px-3 py-2.5 text-sm font-medium rounded-lg text-neutral-400 hover:bg-red-500/10 hover:text-red-400 transition-all duration-200">
            <LogOut className="w-4 h-4 mr-3" />
            Logout
          </button>
        </div>
      </aside>

      {/* Main Content */}
      <main className="flex-1 flex flex-col min-w-0 overflow-hidden">
        <div className="flex-1 overflow-y-auto p-8 lg:px-12 bg-white">
          <div className="max-w-5xl mx-auto">
            <Outlet />
          </div>
        </div>
      </main>
    </div>
  );
}

function ProtectedRoute({ children }: { children: React.ReactNode }) {
  const { token } = useAuth();
  const location = useLocation();

  if (!token) {
    return <Navigate to="/login" state={{ from: location }} replace />;
  }

  return <>{children}</>;
}

import Dashboard from './pages/Dashboard';
import ResearchCreate from './pages/ResearchCreate';
import ResearchDetails from './pages/ResearchDetails';
import Settings from './pages/Settings';
import Login from './pages/Login';

function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <Routes>
          <Route path="/login" element={<Login />} />
          <Route path="/" element={<ProtectedRoute><Layout /></ProtectedRoute>}>
            <Route index element={<Dashboard />} />
            <Route path="research" element={<Dashboard />} />
            <Route path="research/new" element={<ResearchCreate />} />
            <Route path="research/:id" element={<ResearchDetails />} />
            <Route path="settings" element={<Settings />} />
          </Route>
        </Routes>
      </BrowserRouter>
    </QueryClientProvider>
  );
}

export default App;
