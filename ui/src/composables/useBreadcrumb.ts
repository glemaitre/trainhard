import { ref } from "vue";

export interface BreadcrumbLink {
  label: string;
  to: string;
}

export interface BreadcrumbAthlete extends BreadcrumbLink {
  athleteId: string;
}

export interface BreadcrumbSelectOption {
  key: string;
  label: string;
  icon?: string;
  disabled?: boolean;
}

export interface BreadcrumbSelect {
  activeKey: string;
  label: string;
  options: BreadcrumbSelectOption[];
  select: (key: string) => void;
}

export interface Breadcrumb {
  parent?: BreadcrumbLink;
  athlete?: BreadcrumbAthlete;
  current?: string;
  tab?: BreadcrumbSelect;
  block?: BreadcrumbSelect;
  /** The entries a submenu entry owns, e.g. the sections inside a card. */
  entry?: BreadcrumbSelect;
}

interface WorkspaceCrumbItem extends BreadcrumbSelectOption {
  parentKey?: string;
}

/**
 * Turn a workspace nav tree into the tab / side-panel breadcrumb selectors.
 */
export function workspaceCrumbSelects(
  items: WorkspaceCrumbItem[],
  activeTab: string,
  activeBlock: string | null,
  select: (key: string) => void
): Pick<Breadcrumb, "tab" | "block" | "entry"> {
  const tabs = items.filter((item) => item.parentKey == null);
  const activeTabItem = tabs.find((item) => item.key === activeTab);
  const children = items.filter((item) => item.parentKey === activeTab);
  const active = items.find((item) => item.key === activeBlock);
  // An entry one level deeper — a section inside a card — keeps its own parent
  // as the block segment and takes a segment of its own.
  const activeChild = children.find(
    (child) => child.key === active?.key || child.key === active?.parentKey
  );
  const entries = activeChild
    ? items.filter((item) => item.parentKey === activeChild.key)
    : ([] as WorkspaceCrumbItem[]);
  const activeEntry = entries.find((entry) => entry.key === activeBlock);
  return {
    tab: activeTabItem
      ? {
          activeKey: activeTabItem.key,
          label: activeTabItem.label,
          options: tabs,
          select,
        }
      : undefined,
    block: activeChild
      ? {
          activeKey: activeChild.key,
          label: activeChild.label,
          options: children,
          select,
        }
      : undefined,
    entry: activeEntry
      ? {
          activeKey: activeEntry.key,
          label: activeEntry.label,
          options: entries,
          select,
        }
      : undefined,
  };
}

const crumb = ref<Breadcrumb | null>(null);

export function useBreadcrumb() {
  return { crumb };
}

export function setCrumb(next: Breadcrumb | null): void {
  crumb.value = next;
}

export function clearCrumb(): void {
  crumb.value = null;
}
