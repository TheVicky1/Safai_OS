import React from 'react';
import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import type { AuditLogEntry } from '@safaios/shared';
import { formatIstTimestamp } from '@safaios/shared';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { App, escapeCsvCell, exportAuditLogsCsv } from '../App';

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  vi.useRealTimers();
});

function makeAuditLog(overrides: Partial<AuditLogEntry> = {}): AuditLogEntry {
  return {
    id: 'aud-001',
    actor_id: 'user-001',
    actor_role: 'ADMIN',
    action: 'ASSIGN_DRIVER',
    entity_type: 'incident',
    entity_id: 'inc-101',
    before_status: 'ADMIN_REVIEW',
    after_status: 'ASSIGNED',
    created_at: '2026-12-03T11:30:00Z',
    ...overrides,
  };
}

function openAuditLogs() {
  fireEvent.click(screen.getByRole('button', { name: /Audit Logs/i }));
}

describe('SafaiOS Admin Control Center', () => {
  it('enforces VIEWER read-only restrictions and allows ADMIN assignment and rejection', () => {
    render(<App />);
    expect(screen.getByText('SafaiOS Admin')).toBeTruthy();

    // Switch to VIEWER: mutation buttons must be disabled
    fireEvent.change(screen.getByLabelText(/Demo Role Scope/i), {
      target: { value: 'VIEWER' },
    });
    const assignBtn = screen.getByRole('button', { name: /Assign Driver/i });
    expect((assignBtn as HTMLButtonElement).disabled).toBe(true);

    // Switch back to ADMIN: assign driver
    fireEvent.change(screen.getByLabelText(/Demo Role Scope/i), {
      target: { value: 'ADMIN' },
    });
    // Assign driver on selected inc-103
    fireEvent.click(screen.getByRole('button', { name: /Assign Driver/i }));
    expect(screen.getByText(/Assigned Unit MH-01 to inc-103/i)).toBeTruthy();

    // Select inc-101 (AWAITING_CITIZEN_VERIFICATION) to test evidence rejection
    fireEvent.click(
      screen.getByRole('button', {
        name: /Plastic bottles & wrappers piled near Dadar Market Gate/i,
      })
    );
    fireEvent.change(screen.getByLabelText(/Rejection Reason/i), {
      target: { value: 'After-photo is blurry and misses drain grate.' },
    });
    fireEvent.click(screen.getByRole('button', { name: /Reject Evidence/i }));
    expect(screen.getByText(/Status moved to RESOLUTION_REQUIRED/i)).toBeTruthy();
  });
});

describe('CSV cell escaping', () => {
  it.each([
    ['normal text', 'normal text'],
    ['empty strings', ''],
    ['comma values', 'one,two'],
    ['double quote values', 'He said "hello"'],
    ['newline values', 'line one\nline two'],
    ['carriage return values', 'line one\rline two'],
  ])('handles %s', (_description, value) => {
    const expected =
      value === 'one,two'
        ? '"one,two"'
        : value === 'He said "hello"'
          ? '"He said ""hello"""'
          : value === 'line one\nline two'
            ? '"line one\nline two"'
            : value === 'line one\rline two'
              ? '"line one\rline two"'
              : value;

    expect(escapeCsvCell(value)).toBe(expected);
  });

  it('escapes values containing both commas and double quotes', () => {
    expect(escapeCsvCell('He said "one,two"')).toBe('"He said ""one,two"""');
  });
});

describe('Formula injection protection', () => {
  it.each([
    ['=', '=SUM(A1:A2)', "'=SUM(A1:A2)"],
    ['+', '+SUM(A1:A2)', "'+SUM(A1:A2)"],
    ['-', '-danger', "'-danger"],
    ['@', '@command', "'@command"],
  ])('protects values starting with %s', (_character, value, expected) => {
    expect(escapeCsvCell(value)).toBe(expected);
  });

  it('protects formula-like values containing commas and CSV escapes them', () => {
    expect(escapeCsvCell('=SUM(A1,A2)')).toBe('"\'=SUM(A1,A2)"');
  });

  it('does not protect special characters appearing in ordinary text', () => {
    expect(escapeCsvCell('Revenue + costs - tax @ office')).toBe(
      'Revenue + costs - tax @ office'
    );
  });
});

describe('Audit log CSV generation', () => {
  it('generates the five-column headers in the correct order', () => {
    const csv = exportAuditLogsCsv([]);

    expect(csv.split('\n')[0]).toBe(
      'Action,Entity,Transition,Role,Timestamp (IST)'
    );
  });

  it('handles an empty audit log array', () => {
    expect(exportAuditLogsCsv([])).toBe(
      'Action,Entity,Transition,Role,Timestamp (IST)\n'
    );
  });

  it('generates a correctly formatted single audit log row', () => {
    const log = makeAuditLog();

    expect(exportAuditLogsCsv([log])).toBe(
      'Action,Entity,Transition,Role,Timestamp (IST)\n' +
        'ASSIGN_DRIVER,inc-101,ADMIN_REVIEW → ASSIGNED,ADMIN,' +
        `"${formatIstTimestamp(log.created_at)}"`
    );
  });

  it('generates multiple audit log rows in the original order', () => {
    const first = makeAuditLog({ id: 'aud-1', entity_id: 'inc-101', action: 'FIRST' });
    const second = makeAuditLog({ id: 'aud-2', entity_id: 'inc-102', action: 'SECOND' });

    const rows = exportAuditLogsCsv([first, second]).split('\n');

    expect(rows[1]).toContain('FIRST,inc-101');
    expect(rows[2]).toContain('SECOND,inc-102');
  });

  it('uses N/A for missing before_status and after_status', () => {
    const log = makeAuditLog({ before_status: undefined, after_status: undefined });

    expect(exportAuditLogsCsv([log])).toContain(',N/A → N/A,');
  });

  it('formats timestamps using the existing IST convention', () => {
    const log = makeAuditLog({ created_at: '2026-12-03T11:30:00Z' });

    expect(exportAuditLogsCsv([log])).toContain(formatIstTimestamp(log.created_at));
  });

  it('keeps timestamps containing commas within one CSV cell', () => {
    const log = makeAuditLog();
    const timestamp = formatIstTimestamp(log.created_at);

    expect(timestamp).toContain(',');
    expect(exportAuditLogsCsv([log])).toContain(`,"${timestamp}"`);
  });

  it('applies CSV escaping and formula protection to generated rows', () => {
    const log = makeAuditLog({
      action: '=SUM(A1,A2)',
      entity_id: 'inc,101',
    });

    expect(exportAuditLogsCsv([log])).toBe(
      'Action,Entity,Transition,Role,Timestamp (IST)\n' +
        '"\'=SUM(A1,A2)","inc,101",ADMIN_REVIEW → ASSIGNED,ADMIN,' +
        `"${formatIstTimestamp(log.created_at)}"`
    );
  });

  it('does not modify the original audit log data', () => {
    const log = makeAuditLog();
    const original = structuredClone(log);

    exportAuditLogsCsv([log]);

    expect(log).toEqual(original);
  });
});

describe('CSV export UI and role-based accessibility', () => {
  it('shows the Export CSV button in the Audit Logs tab', () => {
    render(<App />);
    openAuditLogs();

    expect(screen.getByRole('button', { name: /Export CSV/i })).toBeTruthy();
  });

  it.each(['VIEWER', 'ADMIN', 'SUPERADMIN'] as const)(
    'keeps Export CSV enabled for %s',
    (role) => {
      render(<App />);
      fireEvent.change(screen.getByLabelText(/Demo Role Scope/i), {
        target: { value: role },
      });
      openAuditLogs();

      expect((screen.getByRole('button', { name: /Export CSV/i }) as HTMLButtonElement).disabled).toBe(false);
    }
  );

  it('clicking Export CSV triggers a CSV file download', () => {
    vi.useFakeTimers();
    const createObjectURL = vi.fn((_blob: Blob) => 'blob:audit-logs');
    vi.stubGlobal('URL', {
      createObjectURL,
      revokeObjectURL: vi.fn(),
    });
    const clickSpy = vi
      .spyOn(HTMLAnchorElement.prototype, 'click')
      .mockImplementation(() => undefined);

    render(<App />);
    openAuditLogs();
    fireEvent.click(screen.getByRole('button', { name: /Export CSV/i }));

    expect(createObjectURL).toHaveBeenCalledOnce();
    expect(createObjectURL.mock.calls[0][0]).toBeInstanceOf(Blob);
    expect(clickSpy).toHaveBeenCalledOnce();
  });

  it('uses audit_logs.csv as the downloaded filename', () => {
    vi.stubGlobal('URL', {
      createObjectURL: vi.fn(() => 'blob:audit-logs'),
      revokeObjectURL: vi.fn(),
    });
    const setAttributeSpy = vi.spyOn(HTMLAnchorElement.prototype, 'setAttribute');
    vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => undefined);

    render(<App />);
    openAuditLogs();
    fireEvent.click(screen.getByRole('button', { name: /Export CSV/i }));

    expect(setAttributeSpy).toHaveBeenCalledWith('download', 'audit_logs.csv');
  });

  it('revokes the temporary object URL after downloading', () => {
    vi.useFakeTimers();
    const revokeObjectURL = vi.fn();
    vi.stubGlobal('URL', {
      createObjectURL: vi.fn(() => 'blob:audit-logs'),
      revokeObjectURL,
    });
    vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => undefined);

    render(<App />);
    openAuditLogs();
    fireEvent.click(screen.getByRole('button', { name: /Export CSV/i }));

    expect(revokeObjectURL).not.toHaveBeenCalled();
    vi.advanceTimersByTime(1000);
    expect(revokeObjectURL).toHaveBeenCalledOnce();
    expect(revokeObjectURL).toHaveBeenCalledWith('blob:audit-logs');
  });
});

