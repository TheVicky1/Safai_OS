import React from 'react';
import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it } from 'vitest';
import { App } from '../App';

afterEach(cleanup);

describe('SafaiOS Driver Console', () => {
  it('shows only driver-assigned incidents and transitions through accept -> start -> evidence', () => {
    render(<App />);
    expect(screen.getByText('SafaiOS Driver Console')).toBeTruthy();
    expect(
      screen.getAllByText('Overflowing cardboard & glass containers behind Metro Exit 2')
        .length
    ).toBeGreaterThan(0);
    expect(
      screen.queryByText('Mixed plastic litter outside Primary School Gate')
    ).toBeNull();

    fireEvent.click(screen.getByRole('button', { name: /Accept Assignment/i }));
    fireEvent.click(screen.getByRole('button', { name: /Start Cleanup/i }));

    fireEvent.change(screen.getByLabelText(/Completion Statement/i), {
      target: { value: 'Removed all cardboard and swept glass shards.' },
    });
    fireEvent.click(screen.getByRole('button', { name: /Submit Cleanup Evidence/i }));

    expect(
      screen.getByText(/Incident moved to AWAITING_CITIZEN_VERIFICATION/i)
    ).toBeTruthy();
  });

  it('filters assignments by All, Active, and Completed status tabs', () => {
    render(<App />);

    const allTab = screen.getByRole('tab', { name: 'All' });
    const activeTab = screen.getByRole('tab', { name: 'Active' });
    const completedTab = screen.getByRole('tab', { name: 'Completed' });

    expect(allTab.getAttribute('aria-selected')).toBe('true');
    expect(activeTab.getAttribute('aria-selected')).toBe('false');
    expect(completedTab.getAttribute('aria-selected')).toBe('false');

    // Active tab shows active assignments
    fireEvent.click(activeTab);
    expect(activeTab.getAttribute('aria-selected')).toBe('true');
    expect(
      screen.getAllByText('Overflowing cardboard & glass containers behind Metro Exit 2')
        .length
    ).toBeGreaterThan(0);

    // Completed tab hides active ASSIGNED incident
    fireEvent.click(completedTab);
    expect(completedTab.getAttribute('aria-selected')).toBe('true');
    expect(
      screen.queryByText('Overflowing cardboard & glass containers behind Metro Exit 2')
    ).toBeNull();

    // Return to Active, complete the incident, and verify it moves to Completed
    fireEvent.click(activeTab);
    fireEvent.click(screen.getByRole('button', { name: /Accept Assignment/i }));
    fireEvent.click(screen.getByRole('button', { name: /Start Cleanup/i }));
    fireEvent.change(screen.getByLabelText(/Completion Statement/i), {
      target: { value: 'Area cleared and swept.' },
    });
    fireEvent.click(screen.getByRole('button', { name: /Submit Cleanup Evidence/i }));

    // Active filter now shows empty state if no other active assignments remain
    expect(
      screen.getByText(/No assignments match the selected status filter/i)
    ).toBeTruthy();

    // Completed filter now includes the submitted incident
    fireEvent.click(completedTab);
    expect(
      screen.getAllByText('Overflowing cardboard & glass containers behind Metro Exit 2')
        .length
    ).toBeGreaterThan(0);

    // All filter shows all driver assignments
    fireEvent.click(allTab);
    expect(allTab.getAttribute('aria-selected')).toBe('true');
    expect(
      screen.getAllByText('Overflowing cardboard & glass containers behind Metro Exit 2')
        .length
    ).toBeGreaterThan(0);
  });

  it('supports ArrowRight/ArrowLeft keyboard navigation and roving tabIndex on filter tabs', () => {
    render(<App />);

    const allTab = screen.getByRole('tab', { name: 'All' });
    const activeTab = screen.getByRole('tab', { name: 'Active' });
    const completedTab = screen.getByRole('tab', { name: 'Completed' });
    const panel = screen.getByRole('tabpanel');

    expect(allTab.tabIndex).toBe(0);
    expect(activeTab.tabIndex).toBe(-1);
    expect(completedTab.tabIndex).toBe(-1);
    expect(panel.getAttribute('aria-labelledby')).toBe(allTab.id);

    allTab.focus();
    fireEvent.keyDown(allTab, { key: 'ArrowRight' });
    expect(activeTab.getAttribute('aria-selected')).toBe('true');
    expect(activeTab.tabIndex).toBe(0);
    expect(allTab.tabIndex).toBe(-1);
    expect(document.activeElement).toBe(activeTab);
    expect(panel.getAttribute('aria-labelledby')).toBe(activeTab.id);

    fireEvent.keyDown(activeTab, { key: 'ArrowRight' });
    expect(completedTab.getAttribute('aria-selected')).toBe('true');
    expect(completedTab.tabIndex).toBe(0);
    expect(document.activeElement).toBe(completedTab);
    expect(panel.getAttribute('aria-labelledby')).toBe(completedTab.id);

    // Wraps around on ArrowRight and ArrowLeft
    fireEvent.keyDown(completedTab, { key: 'ArrowRight' });
    expect(allTab.getAttribute('aria-selected')).toBe('true');
    expect(document.activeElement).toBe(allTab);

    fireEvent.keyDown(allTab, { key: 'ArrowLeft' });
    expect(completedTab.getAttribute('aria-selected')).toBe('true');
    expect(completedTab.tabIndex).toBe(0);
    expect(document.activeElement).toBe(completedTab);
  });
});

