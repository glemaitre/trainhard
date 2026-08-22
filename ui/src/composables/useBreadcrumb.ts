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
): Pick<Breadcrumb, "tab" | "block"> {
  const tabs = items.filter((item) => item.parentKey == null);
  const activeTabItem = tabs.find((item) => item.key === activeTab);
  const children = items.filter((item) => item.parentKey === activeTab);
  const activeChild = children.find((item) => item.key === activeBlock);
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
