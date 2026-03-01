import { NavLink, Outlet } from 'react-router-dom';
import {
  LayoutDashboard, ShieldAlert, Globe, Megaphone,
  BarChart3, Activity
} from 'lucide-react';

const navItems = [
  { to: '/', icon: LayoutDashboard, label: 'Command Center' },
  { to: '/counterfeit', icon: ShieldAlert, label: 'Counterfeits' },
  { to: '/domains', icon: Globe, label: 'Domains' },
  { to: '/ambush', icon: Megaphone, label: 'Ambush Marketing' },
  { to: '/sentiment', icon: BarChart3, label: 'Sentiment' },
];

export default function Layout() {
  return (
    <div className="flex h-screen overflow-hidden">
      {/* Sidebar */}
      <aside className="w-80 bg-white border-r border-coke-border flex flex-col shrink-0">
        {/* Logo */}
        <div className="border-b border-coke-border flex items-center justify-center overflow-hidden px-2 pt-8 h-24">
          <img src="/logo.png" alt="Logo" className="w-full object-contain scale-125" style={{ clipPath: 'inset(0% 5% 47.5% 5%)' }} />
        </div>

        {/* Nav */}
        <nav className="flex-1 p-3 space-y-1 overflow-y-auto">
          {navItems.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              end={item.to === '/'}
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
      <main className="flex-1 overflow-y-auto bg-coke-darker">
        <Outlet />
      </main>
    </div>
  );
}
