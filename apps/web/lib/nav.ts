import {
  ChartLine,
  FolderOpen,
  Image,
  LayoutDashboard,
  ListTodo,
  type LucideIcon,
  PencilLine,
  Settings,
  Sparkles,
} from 'lucide-react';

export interface NavItem {
  id: string;
  labelKey: string;
  href: string;
  icon: LucideIcon;
  enabled: boolean;
  comingInEpic?: number;
}

/**
 * Fuente única de verdad para la navegación de la sidebar. EPIC-6 habilita
 * solo Dashboard; los otros 8 items se renderizan como `aria-disabled` con
 * un tooltip apuntando al EPIC que los hará aterrizar.
 */
export const SIDEBAR_NAV_ITEMS: readonly NavItem[] = [
  {
    id: 'dashboard',
    labelKey: 'sidebar.dashboard',
    href: '/dashboard',
    icon: LayoutDashboard,
    enabled: true,
  },
  {
    id: 'catalog',
    labelKey: 'sidebar.catalog',
    href: '/catalog',
    icon: FolderOpen,
    enabled: true,
  },
  {
    id: 'newKit',
    labelKey: 'sidebar.newKit',
    href: '/new-kit',
    icon: Sparkles,
    enabled: true,
  },
  {
    id: 'templates',
    labelKey: 'sidebar.templates',
    href: '/templates',
    icon: Image,
    enabled: true,
  },
  {
    id: 'queue',
    labelKey: 'sidebar.queue',
    href: '/queue',
    icon: ListTodo,
    enabled: true,
  },
  {
    id: 'editor',
    labelKey: 'sidebar.editor',
    href: '/editor',
    icon: PencilLine,
    enabled: true,
  },
  {
    id: 'providers',
    labelKey: 'sidebar.providers',
    href: '/providers',
    icon: ChartLine,
    enabled: true,
  },
  {
    id: 'settings',
    labelKey: 'sidebar.settings',
    href: '/settings',
    icon: Settings,
    enabled: true,
  },
];
