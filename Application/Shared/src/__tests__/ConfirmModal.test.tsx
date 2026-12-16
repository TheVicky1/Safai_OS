// @vitest-environment jsdom
import React from 'react';
import { describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, within } from '@testing-library/react';
import { ConfirmModal } from '../components/ConfirmModal';

describe('ConfirmModal', () => {
  it('renders nothing when isOpen is false', () => {
    render(
      <ConfirmModal
        isOpen={false}
        title="Delete record"
        description="This action cannot be undone."
        confirmLabel="Confirm"
        cancelLabel="Cancel"
        onConfirm={vi.fn()}
        onCancel={vi.fn()}
      />,
    );

    expect(screen.queryByRole('dialog')).toBeNull();
  });

  it('renders dialog with ARIA attributes when open', () => {
    render(
      <ConfirmModal
        isOpen
        title="Reject cleanup evidence"
        description="Are you sure you want to reject this submission?"
        confirmLabel="Reject"
        cancelLabel="Keep"
        variant="danger"
        onConfirm={vi.fn()}
        onCancel={vi.fn()}
      />,
    );

    const dialog = screen.getByRole('dialog', { name: /reject cleanup evidence/i });
    expect(dialog.getAttribute('aria-modal')).toBe('true');
    expect(dialog.getAttribute('aria-labelledby')).toBeTruthy();
    expect(dialog.getAttribute('aria-describedby')).toBeTruthy();
    expect(screen.getByText(/are you sure you want to reject this submission\?/i)).toBeTruthy();
  });

  it('calls onConfirm and onCancel when action buttons are clicked', () => {
    const onConfirm = vi.fn();
    const onCancel = vi.fn();

    render(
      <ConfirmModal
        isOpen
        title="Confirm action"
        description="Proceed with this operation."
        confirmLabel="Confirm"
        cancelLabel="Cancel"
        onConfirm={onConfirm}
        onCancel={onCancel}
      />,
    );

    fireEvent.click(screen.getByRole('button', { name: 'Confirm' }));
    expect(onConfirm).toHaveBeenCalledTimes(1);

    fireEvent.click(screen.getByRole('button', { name: 'Cancel' }));
    expect(onCancel).toHaveBeenCalledTimes(1);
  });

  it('closes on Escape key and restores focus on close', () => {
    const onCancel = vi.fn();
    const trigger = document.createElement('button');
    trigger.textContent = 'Trigger';
    document.body.appendChild(trigger);
    trigger.focus();

    const { rerender } = render(
      <ConfirmModal
        isOpen
        title="Discard changes"
        description="Unsaved edits will be lost."
        confirmLabel="Discard"
        cancelLabel="Stay"
        onConfirm={vi.fn()}
        onCancel={onCancel}
      />,
    );

    fireEvent.keyDown(document, { key: 'Escape' });
    expect(onCancel).toHaveBeenCalledTimes(1);

    rerender(
      <ConfirmModal
        isOpen={false}
        title="Discard changes"
        description="Unsaved edits will be lost."
        confirmLabel="Discard"
        cancelLabel="Stay"
        onConfirm={vi.fn()}
        onCancel={onCancel}
      />,
    );

    expect(document.activeElement).toBe(trigger);
    trigger.remove();
  });

  it('uses the latest onCancel callback without losing the opening trigger', () => {
    const trigger = document.createElement('button');
    trigger.textContent = 'Trigger';
    document.body.appendChild(trigger);
    trigger.focus();

    const initialCancel = vi.fn();
    const latestCancel = vi.fn();
    const { rerender } = render(
      <ConfirmModal
        isOpen
        title="Discard changes"
        description="Unsaved edits will be lost."
        confirmLabel="Discard"
        cancelLabel="Stay"
        onConfirm={vi.fn()}
        onCancel={initialCancel}
      />,
    );

    rerender(
      <ConfirmModal
        isOpen
        title="Discard changes"
        description="Unsaved edits will be lost."
        confirmLabel="Discard"
        cancelLabel="Stay"
        onConfirm={vi.fn()}
        onCancel={() => latestCancel()}
      />,
    );

    fireEvent.keyDown(document, { key: 'Escape' });
    expect(initialCancel).not.toHaveBeenCalled();
    expect(latestCancel).toHaveBeenCalledTimes(1);

    rerender(
      <ConfirmModal
        isOpen={false}
        title="Discard changes"
        description="Unsaved edits will be lost."
        confirmLabel="Discard"
        cancelLabel="Stay"
        onConfirm={vi.fn()}
        onCancel={latestCancel}
      />,
    );

    expect(document.activeElement).toBe(trigger);
    trigger.remove();
  });

  it('wraps keyboard focus between the action buttons', () => {
    render(
      <ConfirmModal
        isOpen
        title="Confirm action"
        description="Proceed with this operation."
        confirmLabel="Confirm"
        cancelLabel="Cancel"
        onConfirm={vi.fn()}
        onCancel={vi.fn()}
      />,
    );

    const dialogs = screen.getAllByRole('dialog', { name: 'Confirm action' });
    const dialog = dialogs[dialogs.length - 1];
    const cancelButton = within(dialog).getByRole('button', { name: 'Cancel' });
    const confirmButton = within(dialog).getByRole('button', { name: 'Confirm' });

    cancelButton.focus();
    fireEvent.keyDown(document, { key: 'Tab', shiftKey: true });
    expect(document.activeElement).toBe(confirmButton);

    fireEvent.keyDown(document, { key: 'Tab' });
    expect(document.activeElement).toBe(cancelButton);
  });
});
