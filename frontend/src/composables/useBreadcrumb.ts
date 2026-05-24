import { ref } from 'vue'

export interface BreadcrumbLink {
  label: string
  to: string
}

export interface Breadcrumb {
  parent?: BreadcrumbLink
  current?: string
}

const crumb = ref<Breadcrumb | null>(null)

export function useBreadcrumb() {
  return { crumb }
}

export function setCrumb(next: Breadcrumb | null): void {
  crumb.value = next
}

export function clearCrumb(): void {
  crumb.value = null
}
