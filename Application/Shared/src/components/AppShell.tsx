import React, { useEffect, useId, useState } from 'react';

export interface NavItem<T extends string> {
  id: T;
  label: string;
  icon: React.ReactNode;
  count?: number;
}

export interface AppShellProps<T extends string> {
  brandTitle: string;
  brandSubtitle: string;
  brandBadge: string;
  navItems: NavItem<T>[];
  activeTab: T;
  onTabChange: (tab: T) => void;
  topBarRight?: React.ReactNode;
  sidebarFooter?: React.ReactNode;
  children: React.ReactNode;
}

export function AppShell<T extends string>({
  brandTitle,
  brandSubtitle,
  brandBadge,
  navItems,
  activeTab,
  onTabChange,
  topBarRight,
  sidebarFooter,
  children,
}: AppShellProps<T>) {
  const [isMobileNavOpen, setIsMobileNavOpen] = useState(false);
  const sidebarId = useId();

  useEffect(() => {
    if (!isMobileNavOpen) {
      return;
    }

    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        setIsMobileNavOpen(false);
      }
    };

    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [isMobileNavOpen]);

  return (
    <div className="safai-layout">
      <a className="safai-skip-link" href="#main-content">
        Skip to content
      </a>

      <aside
        id={sidebarId}
        className={`safai-sidebar ${isMobileNavOpen ? 'is-open' : ''}`}
      >
        <div className="safai-brand">
          <div className="safai-brand-icon" aria-hidden="true">
            S
          </div>
          <div>
            <div className="safai-brand-title">{brandTitle}</div>
            <div className="safai-brand-sub">{brandSubtitle}</div>
          </div>
        </div>

        <nav className="safai-nav" aria-label={`${brandTitle} navigation`}>
          {navItems.map((item) => (
            <button
              key={item.id}
              type="button"
              className={`safai-nav-btn ${activeTab === item.id ? 'active' : ''}`}
              onClick={() => {
                onTabChange(item.id);
                setIsMobileNavOpen(false);
              }}
            >
              <span className="safai-nav-btn-left">
                {item.icon}
                <span>{item.label}</span>
              </span>
              {item.count !== undefined && (
                <span className="safai-nav-count">{item.count}</span>
              )}
            </button>
          ))}
        </nav>

        {sidebarFooter && <div className="safai-sidebar-footer">{sidebarFooter}</div>}
      </aside>

      <div className="safai-main">
        <header className="safai-topbar">
          <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
            <button
              type="button"
              className="safai-menu-toggle"
              aria-label={isMobileNavOpen ? 'Close navigation menu' : 'Open navigation menu'}
              aria-expanded={isMobileNavOpen}
              aria-controls={sidebarId}
              onClick={() => setIsMobileNavOpen((isOpen) => !isOpen)}
            >
              Menu
            </button>
            <span className="safai-badge safai-badge--success">{brandBadge}</span>
            <span className="safai-muted">Server-Authoritative Workflow</span>
          </div>
          {topBarRight}
        </header>

        <main id="main-content" className="safai-content" tabIndex={-1}>
          {children}
        </main>
      </div>
    </div>
  );
}

