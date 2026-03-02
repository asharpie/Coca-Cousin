import { useState } from 'react';
import { NavLink, Outlet, useLocation } from 'react-router-dom';
import {
  LayoutDashboard, ShieldAlert, Globe, Megaphone,
  BarChart3, Activity, Menu, X
} from 'lucide-react';

const navItems = [
  { to: '/', icon: LayoutDashboard, label: 'Command Center' },
  { to: '/counterfeit', icon: ShieldAlert, label: 'Counterfeits' },
  { to: '/domains', icon: Globe, label: 'Domains' },
  { to: '/ambush', icon: Megaphone, label: 'Ambush Marketing' },
  { to: '/sentiment', icon: BarChart3, label: 'Sentiment' },
];

export default function Layout() {
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const location = useLocation();

  // Close sidebar on navigation (mobile)
  const handleNavClick = () => setSidebarOpen(false);

  return (
    <div className="flex h-screen overflow-hidden">
      {/* Mobile top bar */}
      <div className="fixed top-0 left-0 right-0 z-40 md:hidden bg-white border-b border-coke-border flex items-center justify-between px-4 h-14">
        <button
          onClick={() => setSidebarOpen(true)}
          className="p-2 -ml-2 rounded-lg hover:bg-gray-100 transition-colors"
          aria-label="Open menu"
        >
          <Menu className="w-5 h-5 text-gray-600" />
        </button>
        <img src="/logo.png" alt="Logo" className="h-8 object-contain" style={{ clipPath: 'inset(0% 5% 47.5% 5%)' }} />
        <div className="flex items-center gap-1.5">
          <Activity className="w-3 h-3 text-coke-green animate-pulse-dot" />
          <span className="text-[10px] text-gray-400">Active</span>
        </div>
      </div>

      {/* Mobile overlay */}
      {sidebarOpen && (
        <div
          className="fixed inset-0 bg-black/40 z-40 md:hidden"
          onClick={() => setSidebarOpen(false)}
        />
      )}

      {/* Sidebar */}
      <aside className={`
        fixed inset-y-0 left-0 z-50 w-72 bg-white border-r border-coke-border flex flex-col shrink-0
        transform transition-transform duration-300 ease-in-out
        md:relative md:translate-x-0 md:w-80
        ${sidebarOpen ? 'translate-x-0' : '-translate-x-full'}
      `}>
        {/* Logo + close button */}
        <div className="border-b border-coke-border flex items-center justify-between overflow-hidden px-2 pt-8 h-24">
          <img src="/logo.png" alt="Logo" className="w-full object-contain scale-125" style={{ clipPath: 'inset(0% 5% 47.5% 5%)' }} />
          <button
            onClick={() => setSidebarOpen(false)}
            className="md:hidden absolute top-3 right-3 p-1.5 rounded-lg hover:bg-gray-100 transition-colors"
            aria-label="Close menu"
          >
            <X className="w-5 h-5 text-gray-500" />
          </button>
        </div>

        {/* Nav */}
        <nav className="flex-1 p-3 space-y-1 overflow-y-auto">
          {navItems.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              end={item.to === '/'}
              onClick={handleNavClick}
              className={({ isActive }) =>
                `flex items-center gap-3 px-3 py-2.5 rounded-lg text-sm font-medium transition-all ${
                  isActive
                    ? 'bg-gradient-to-r from-coke-coral/20 to-coke-peach/20 text-coke-coral border border-coke-coral/30'
                    : 'text-gray-500 hover:bg-coke-sky/20 hover:text-gray-700'
                }`
              }
            >
              <item.icon className="w-4 h-4 shrink-0" />
              {item.label}
            </NavLink>
          ))}
        </nav>

        {/* Footer */}
        <div className="p-4 border-t border-coke-border">
          <div className="flex items-center gap-2 text-xs text-gray-400">
            <Activity className="w-3 h-3 text-coke-green animate-pulse-dot" />
            <span>System Active — Demo Mode</span>
          </div>
          <p className="text-[10px] text-gray-400 mt-1">FIFA World Cup 2026™</p>
        </div>
      </aside>

      {/* Main Content */}
      <main className="flex-1 overflow-y-auto bg-coke-darker pt-14 md:pt-0">
        <Outlet />
      </main>
    </div>
  );
}
