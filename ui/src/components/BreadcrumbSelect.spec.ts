import { mount } from '@vue/test-utils'
import { describe, expect, it, vi } from 'vitest'
import BreadcrumbSelect from './BreadcrumbSelect.vue'

function mountSelect(select: () => void) {
  return mount(BreadcrumbSelect, {
    props: {
      label: 'Section',
      select: {
        activeKey: 'analysis',
        label: 'Analysis',
        options: [
          { key: 'overview', label: 'Overview' },
          { key: 'analysis', label: 'Analysis' },
          { key: 'laps', label: 'Laps', disabled: true },
        ],
        select,
      },
    },
  })
}

describe('BreadcrumbSelect', () => {
  it('shows the active label and marks the active option', async () => {
    const wrapper = mountSelect(vi.fn())

    expect(wrapper.get('.breadcrumb-trigger').text()).toBe('Analysis')

    await wrapper.get('.breadcrumb-trigger').trigger('click')

    const options = wrapper.findAll('.breadcrumb-option')
    expect(options.map((option) => option.text())).toEqual([
      'Overview',
      'Analysis',
      'Laps',
    ])
    expect(wrapper.get('.breadcrumb-option.selected').text()).toBe('Analysis')
    expect(options[2].attributes('disabled')).toBeDefined()
  })

  it('selects an option and closes the menu', async () => {
    const select = vi.fn()
    const wrapper = mountSelect(select)
    await wrapper.get('.breadcrumb-trigger').trigger('click')

    await wrapper.findAll('.breadcrumb-option')[0].trigger('click')

    expect(select).toHaveBeenCalledWith('overview')
    expect(wrapper.find('.dropdown-panel').exists()).toBe(false)
  })
})
