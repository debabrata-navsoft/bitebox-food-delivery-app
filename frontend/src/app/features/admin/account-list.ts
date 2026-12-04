import { inject } from '@angular/core';
import { SelectOption } from 'nexprime';
import { AuthService } from '../../core/auth/auth.service';
import { AdminUsersService } from '../../core/services/admin/admin-users.service';
import { NotificationService } from '../../core/services/notification.service';
import {
  AccountKind,
  AccountStatusData,
  openAccountStatus,
  statusChanged,
} from '../../shared/components/account-status-dialog/account-status-dialog';
import { BbDialog } from '../../shared/dialog/bb-dialog';
import { USER_STATUS_META, UserStatus } from '../../core/models/user.models';
import {
  TableAction,
  TableBadge,
  TableColumn,
} from '../../shared/components/data-table/data-table.models';

export const shortId = (id: string) => '#' + id.slice(-8).toUpperCase();

export const selectOptions = (
  all: string,
  labels: Record<string, string | { label: string }>,
  keys = Object.keys(labels),
): SelectOption[] => [
  { value: '', label: all },
  ...keys.map((value) => {
    const l = labels[value];
    return { value, label: typeof l === 'string' ? l : l.label };
  }),
];

export const accountStatusBadge = (
  u: { status: UserStatus; statusReason?: string | null },
  opts: { onlyIfInactive?: boolean } = {},
): TableBadge | null => {
  const meta = USER_STATUS_META[u.status];
  if (opts.onlyIfInactive && u.status === 'active') return null;
  return {
    label: opts.onlyIfInactive ? `Account ${meta.label.toLowerCase()}` : meta.label,
    tone: meta.tone,
    title: u.statusReason ?? '',
  };
};

interface Person {
  id: string;
  name: string;
  email: string;
  avatarUrl?: string | null;
}

export const personColumn = <T extends Person>(label: string, route: string): TableColumn<T> => ({
  label,
  avatar: (u) => ({ name: u.name, imageUrl: u.avatarUrl }),
  value: (u) => u.name,
  link: (u) => [route, u.id],
  sub: (u) => u.email,
  tag: (u) => shortId(u.id),
});

export const viewEditActions = <T extends { id: string }>(
  base: string,
  canEdit: (row: T) => boolean,
): TableAction<T>[] => [
  { icon: 'eye', label: 'View', link: (r) => [base, r.id] },
  { icon: 'pencil', label: 'Edit', link: (r) => [base, r.id, 'edit'], show: canEdit },
];

type Rating = { average: number; count: number } | null | undefined;

export const stars = (r: Rating): string | null => (r?.count ? `★ ${r.average.toFixed(1)}` : null);

export const ratingColumn = <T>(get: (row: T) => Rating): TableColumn<T> => ({
  label: 'Rating',
  value: (row) => stars(get(row)),
  sub: (row) => {
    const r = get(row);
    return r?.count ? `${r.count} ratings` : null;
  },
  align: 'end',
});

type StatusAccount = AccountStatusData['user'] & { id: string };

export function statusAction<T>(
  kind: Exclude<AccountKind, 'admins'>,
  list: { reload(): void },
  account = (row: T) => row as StatusAccount | null,
): TableAction<T> {
  const auth = inject(AuthService);
  const dialog = inject(BbDialog);
  const notify = inject(NotificationService);
  const users = inject(AdminUsersService);
  return {
    icon: 'shield-alert',
    label: 'Change status',
    show: (row) => !!account(row) && auth.can(`${kind}:status`, 'accounts:suspend'),
    run: (row) => {
      const user = account(row)!;
      openAccountStatus(dialog, {
        user,
        kind,
        save: (status, reason) => users.setStatus(user.id, status, reason),
      }).subscribe((updated) => {
        notify.success(statusChanged(updated));
        list.reload();
      });
    },
  };
}
