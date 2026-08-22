import { flushPromises, mount } from '@vue/test-utils'
import { describe, expect, it, vi } from 'vitest'
import AthleteProfile from './AthleteProfile.vue'
import type { AthleteDetail } from '../lib/api'

const athlete: AthleteDetail = {
  athlete_id: '00000000-0000-0000-0000-000000000001',
  tp_athlete_id: null,
  first_name: 'Julian',
  last_name: 'Lemaitre',
  email: null,
  workout_count: 0,
  settings: null,
  settings_synced_at: null,
  last_workout_synced_at: null,
}

function mountProfile(editAthlete = vi.fn().mockResolvedValue(undefined)) {
  const wrapper = mount(AthleteProfile, {
    props: {
      athlete,
      isOwnProfile: true,
      editAthlete,
      refreshProfile: vi.fn().mockResolvedValue(undefined),
      refreshZones: vi.fn().mockResolvedValue(undefined),
      syncActivitiesFn: vi.fn().mockResolvedValue(undefined),
    },
  })
  return { wrapper, editAthlete }
}

describe('AthleteProfile TrainingPeaks connect', () => {
  it('links the workspace to the entered TrainingPeaks athlete id', async () => {
    const { wrapper, editAthlete } = mountProfile()

    const open = wrapper
      .findAll('button')
      .find((b) => b.text() === 'Connect to TrainingPeaks')
    await open!.trigger('click')

    await wrapper.get('.connect-form input').setValue('5783250')
    await wrapper.get('.connect-form').trigger('submit')
    await flushPromises()

    expect(editAthlete).toHaveBeenCalledWith({ tp_athlete_id: 5783250 })
    expect(wrapper.emitted('updated')).toBeTruthy()
  })

  it('reports an invalid id instead of calling the API', async () => {
    const { wrapper, editAthlete } = mountProfile()

    const open = wrapper
      .findAll('button')
      .find((b) => b.text() === 'Connect to TrainingPeaks')
    await open!.trigger('click')

    await wrapper.get('.connect-form').trigger('submit')
    await flushPromises()

    expect(editAthlete).not.toHaveBeenCalled()
    expect(wrapper.text()).toContain('Enter a valid TrainingPeaks athlete id.')
  })
})

describe('AthleteProfile personal info', () => {
  it('sends the edited age as a number', async () => {
    const { wrapper, editAthlete } = mountProfile()

    const edit = wrapper.findAll('button').find((b) => b.text() === 'Edit')
    await edit!.trigger('click')

    const age = wrapper.get('.edit-form input[type="number"]')
    await age.setValue('34')
    await wrapper.get('.edit-form').trigger('submit')
    await flushPromises()

    expect(editAthlete).toHaveBeenCalledWith(
      expect.objectContaining({
        settings_patch: expect.objectContaining({ age: 34 }),
      }),
    )
  })
})
