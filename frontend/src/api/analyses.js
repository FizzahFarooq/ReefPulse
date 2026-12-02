import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api } from './client'

export const ACTIVE = ['queued', 'processing']
const POLL_MS = 2000 // status must be shown within 5 s of a change (PER-5)

export function useAnalyses(limit = 6) {
  return useQuery({
    queryKey: ['analyses', { limit }],
    queryFn: () => api.get('/analyses', { params: { limit } }).then((r) => r.data),
    // keep polling while any listed job is still running
    refetchInterval: (q) =>
      q.state.data?.analyses.some((a) => ACTIVE.includes(a.status)) ? POLL_MS : false,
  })
}

export function useAnalysis(id) {
  return useQuery({
    queryKey: ['analysis', id],
    queryFn: () => api.get(`/analyses/${id}`).then((r) => r.data.analysis),
    refetchInterval: (q) => (ACTIVE.includes(q.state.data?.status) ? POLL_MS : false),
  })
}

export function useLocations() {
  return useQuery({
    queryKey: ['locations'],
    queryFn: () => api.get('/locations').then((r) => r.data.locations),
  })
}

export function useCreateAnalysis(onProgress) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (formData) =>
      api
        .post('/analyses', formData, {
          headers: { 'Content-Type': 'multipart/form-data' },
          onUploadProgress: (e) => e.total && onProgress?.(Math.round((100 * e.loaded) / e.total)),
        })
        .then((r) => r.data.analysis),
    onSuccess: (analysis) => {
      qc.setQueryData(['analysis', analysis.id], analysis)
      qc.invalidateQueries({ queryKey: ['analyses'] })
      qc.invalidateQueries({ queryKey: ['locations'] })
    },
  })
}

export function useRetryAnalysis(id) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: () => api.post(`/analyses/${id}/retry`).then((r) => r.data.analysis),
    onSuccess: (analysis) => {
      qc.setQueryData(['analysis', id], analysis)
      qc.invalidateQueries({ queryKey: ['analyses'] })
    },
  })
}

export function useModelInfo() {
  return useQuery({
    queryKey: ['model'],
    queryFn: () => api.get('/model').then((r) => r.data),
    staleTime: Infinity,
  })
}

export function useClasses() {
  return useQuery({
    queryKey: ['classes'],
    queryFn: () => api.get('/classes').then((r) => r.data.classes),
    staleTime: Infinity,
  })
}
