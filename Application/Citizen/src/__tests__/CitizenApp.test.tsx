
import React from 'react';
import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it } from 'vitest';
import { App } from '../App';

const originalGeolocation = Object.getOwnPropertyDescriptor(navigator, 'geolocation');

afterEach(() => {
  cleanup();

  if (originalGeolocation) {
    Object.defineProperty(navigator, 'geolocation', originalGeolocation);
  } else {
    Reflect.deleteProperty(navigator, 'geolocation');
  }
});

function openReportForm() {
  render(<App />);
  fireEvent.click(screen.getAllByRole('button', { name: /Report Waste/i })[0]);
}

function getFilterCount(label: string): number {
  const button = screen.getByRole('button', {
    name: new RegExp(`^${label}`, 'i'),
  });

  const badge = button.querySelector('span');

  return Number(badge?.textContent);
}

describe('SafaiOS Citizen Platform', () => {
  it('renders citizen reports and approves cleanup into CLOSED + Safai Coins credit', () => {
    render(<App />);

    expect(screen.getByText('SafaiOS Citizen')).toBeTruthy();

    expect(
      screen.getAllByText('Plastic bottles & wrappers piled near Dadar Market Gate').length
    ).toBeGreaterThan(0);

    fireEvent.click(screen.getByRole('button', { name: /Approve Cleanup/i }));

    expect(screen.getByText(/Idempotent Safai Coins entry recorded/i)).toBeTruthy();

    expect(screen.getByText(/Safai Coins \(100\)/i)).toBeTruthy();
  });

  it('allows creating and submitting a new waste report', () => {
    openReportForm();

    fireEvent.change(screen.getByLabelText(/Incident Title/i), {
      target: { value: 'Overflowing bin near Station Road' },
    });

    fireEvent.change(screen.getByLabelText(/Description/i), {
      target: { value: 'Plastic bags blocking sidewalk' },
    });

    fireEvent.click(screen.getByRole('button', { name: /Submit Incident Report/i }));

    expect(screen.getAllByText('Overflowing bin near Station Road').length).toBeGreaterThan(0);
  });

  it('updates the In Progress count when a new report is created', () => {
    render(<App />);

    const initialCount = getFilterCount('In Progress');

    fireEvent.click(screen.getAllByRole('button', { name: /Report Waste/i })[0]);

    fireEvent.change(screen.getByLabelText(/Incident Title/i), {
      target: { value: 'New count test report' },
    });

    fireEvent.change(screen.getByLabelText(/Description/i), {
      target: { value: 'Testing incident count updates' },
    });

    fireEvent.click(screen.getByRole('button', { name: /Submit Incident Report/i }));

    expect(getFilterCount('In Progress')).toBe(initialCount + 1);
  });

  it('updates the Closed count when a report is approved', () => {
    render(<App />);

    const initialCount = getFilterCount('Closed');

    fireEvent.click(screen.getByRole('button', { name: /Approve Cleanup/i }));

    expect(getFilterCount('Closed')).toBe(initialCount + 1);
  });

  it('fills coordinates when GPS location is successfully retrieved', () => {
    Object.defineProperty(navigator, 'geolocation', {
      configurable: true,
      value: {
        getCurrentPosition: (success: PositionCallback) => {
          success({
            coords: {
              latitude: 18.5204,
              longitude: 73.8567,
            },
            timestamp: Date.now(),
          } as GeolocationPosition);
        },
      },
    });

    openReportForm();

    fireEvent.click(screen.getByRole('button', { name: /Use Current Location/i }));

    expect((screen.getByLabelText(/Latitude/i) as HTMLInputElement).value).toBe('18.520400');

    expect((screen.getByLabelText(/Longitude/i) as HTMLInputElement).value).toBe('73.856700');

    expect(screen.getByRole('status').textContent).toContain(
      'Current location captured successfully.'
    );
  });

  it('displays an error when GPS permission is denied', () => {
    Object.defineProperty(navigator, 'geolocation', {
      configurable: true,
      value: {
        getCurrentPosition: (_success: PositionCallback, error: PositionErrorCallback) => {
          error({
            code: 1,
            message: 'Permission denied',
            PERMISSION_DENIED: 1,
            POSITION_UNAVAILABLE: 2,
            TIMEOUT: 3,
          });
        },
      },
    });

    openReportForm();

    fireEvent.click(screen.getByRole('button', { name: /Use Current Location/i }));

    expect(screen.getByRole('status').textContent).toContain('Location permission denied');
  });

  it('rejects invalid coordinates when submitting a report', () => {
    openReportForm();

    fireEvent.change(screen.getByLabelText(/Incident Title/i), {
      target: { value: 'Invalid location report' },
    });

    fireEvent.change(screen.getByLabelText(/Description/i), {
      target: { value: 'Testing invalid coordinates' },
    });

    fireEvent.change(screen.getByLabelText(/Latitude/i), {
      target: { value: '91' },
    });

    fireEvent.change(screen.getByLabelText(/Longitude/i), {
      target: { value: '73.8567' },
    });

    fireEvent.click(screen.getByRole('button', { name: /Submit Incident Report/i }));

    expect(screen.getByRole('status').textContent).toContain('Please enter valid latitude');

    expect(screen.queryByText('Invalid location report')).toBeNull();
  });

  it('accepts zero latitude and longitude when submitting a report', () => {
    openReportForm();

    fireEvent.change(screen.getByLabelText(/Incident Title/i), {
      target: { value: 'Report at Null Island' },
    });

    fireEvent.change(screen.getByLabelText(/Description/i), {
      target: { value: 'Testing valid zero coordinates' },
    });

    fireEvent.change(screen.getByLabelText(/Latitude/i), {
      target: { value: '0' },
    });

    fireEvent.change(screen.getByLabelText(/Longitude/i), {
      target: { value: '0' },
    });

    fireEvent.click(screen.getByRole('button', { name: /Submit Incident Report/i }));

    expect(screen.getAllByText('Report at Null Island').length).toBeGreaterThan(0);
    expect(screen.getByText(/Dadar West, Mumbai \(0, 0\)/)).toBeTruthy();
  });
});
