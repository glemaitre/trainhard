import { reactive, ref } from "vue";
import { api, type ThresholdHistoryPage, type ThresholdMetric } from "../lib/api";

export const THRESHOLD_HISTORY_PAGE_SIZE = 10;

function emptyPage(pageSize: number): ThresholdHistoryPage {
  return { items: [], total: 0, page: 1, page_size: pageSize };
}

export function useThresholdHistory(
  athleteId: () => string,
  metric: ThresholdMetric,
  pageSize = THRESHOLD_HISTORY_PAGE_SIZE
) {
  const page = ref<ThresholdHistoryPage>(emptyPage(pageSize));
  const loading = ref(false);
  const error = ref<string | null>(null);
  let loadId = 0;

  async function load(next = page.value.page) {
    const id = ++loadId;
    loading.value = true;
    error.value = null;
    try {
      const data = await api.thresholdHistory(athleteId(), metric, next, pageSize);
      if (id !== loadId) return;
      page.value = data;
    } catch (e) {
      if (id !== loadId) return;
      error.value = (e as Error).message;
    } finally {
      if (id === loadId) loading.value = false;
    }
  }

  function reset() {
    loadId += 1;
    page.value = emptyPage(pageSize);
    loading.value = false;
    error.value = null;
  }

  return reactive({ page, loading, error, load, reset });
}
