// @vitest-environment jsdom

import React from 'react';
import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { AppShell } from '../components/AppShell';

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

function renderAppShell(onTabChange = vi.fn()) {
  render(
    <AppShell
      brandTitle="SafaiOS"
      brandSubtitle="Operations"
      brandBadge="Online"
      navItems={[
        { id: 'overview', label: 'Overview', icon: <span aria-hidden="true">O</span> },
        { id: 'reports', label: 'Reports', icon: <span aria-hidden="true">R</span> },
      ]}
      activeTab="overview"
      onTabChange={onTabChange}
    >
      <p>Dashboard content</p>
    </AppShell>
  );
  return onTabChange;
}

describe('AppShell', () => {
  it('renders a skip link targeting the focusable main content', () => {
    renderAppShell();

    const skipLink = screen.getByRole('link', { name: 'Skip to content' });
    const main = document.getElementById('main-content');

    expect(skipLink.getAttribute('href')).toBe('#main-content');
    expect(main).toBeTruthy();
    expect(main?.tabIndex).toBe(-1);
  });

  it('exposes and toggles the navigation drawer state accessibly', () => {
    renderAppShell();

    const menuToggle = screen.getByRole('button', { name: 'Open navigation menu' });
    const sidebarId = menuToggle.getAttribute('aria-controls');
    const sidebar = sidebarId ? document.getElementById(sidebarId) : null;

    expect(menuToggle.getAttribute('aria-expanded')).toBe('false');
    expect(sidebarId).toBeTruthy();
    expect(sidebar).toBeTruthy();

    fireEvent.click(menuToggle);

    expect(
      screen.getByRole('button', { name: 'Close navigation menu' }).getAttribute('aria-expanded')
    ).toBe('true');
  });

  it('moves focus into the drawer when opened at mobile widths', () => {
    vi.stubGlobal('matchMedia', vi.fn(() => ({ matches: true })));
    renderAppShell();

    const menuToggle = screen.getByRole('button', { name: 'Open navigation menu' });
    menuToggle.focus();
    fireEvent.click(menuToggle);

    expect(document.activeElement).toBe(screen.getByRole('button', { name: 'Overview' }));
  });

  it('keeps focus on the menu toggle when opened at desktop widths', () => {
    vi.stubGlobal('matchMedia', vi.fn(() => ({ matches: false })));
    renderAppShell();

    const menuToggle = screen.getByRole('button', { name: 'Open navigation menu' });
    menuToggle.focus();
    fireEvent.click(menuToggle);

    expect(document.activeElement).toBe(menuToggle);
  });

  it('closes the navigation drawer when Escape is pressed', () => {
    renderAppShell();

    fireEvent.click(screen.getByRole('button', { name: 'Open navigation menu' }));
    const navButton = screen.getByRole('button', { name: 'Reports' });
    navButton.focus();
    fireEvent.keyDown(window, { key: 'Escape' });

    expect(
      screen.getByRole('button', { name: 'Open navigation menu' }).getAttribute('aria-expanded')
    ).toBe('false');
    expect(document.activeElement).toBe(
      screen.getByRole('button', { name: 'Open navigation menu' })
    );
  });

  it('changes tabs and closes the navigation drawer after selecting an item', () => {
    const onTabChange = renderAppShell();

    fireEvent.click(screen.getByRole('button', { name: 'Open navigation menu' }));
    const reportsButton = screen.getByRole('button', { name: 'Reports' });
    reportsButton.focus();
    fireEvent.click(reportsButton);

    expect(onTabChange).toHaveBeenCalledWith('reports');
    expect(
      screen.getByRole('button', { name: 'Open navigation menu' }).getAttribute('aria-expanded')
    ).toBe('false');
    expect(document.activeElement).toBe(
      screen.getByRole('button', { name: 'Open navigation menu' })
    );
  });

  it('does not move focus when closing the drawer while focus is outside it', () => {
    renderAppShell();

    fireEvent.click(screen.getByRole('button', { name: 'Open navigation menu' }));
    const skipLink = screen.getByRole('link', { name: 'Skip to content' });
    skipLink.focus();
    fireEvent.keyDown(window, { key: 'Escape' });

    expect(document.activeElement).toBe(skipLink);
  });
});
